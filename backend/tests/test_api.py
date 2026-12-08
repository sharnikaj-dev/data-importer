from __future__ import annotations

import csv
import io
import json

from conftest import CUSTOMER_MAPPING, schema_by_name, upload_sample


def _validated_customer_job(client):
    schema = schema_by_name(client, "Customer Contacts")
    upload = upload_sample(client, schema["id"])
    assert upload.status_code == 201, upload.get_json()
    job_id = upload.get_json()["job_id"]

    validation = client.post(
        f"/api/imports/{job_id}/validate",
        json={"mapping": CUSTOMER_MAPPING},
    )
    assert validation.status_code == 200, validation.get_json()
    return job_id, validation.get_json()


def test_health_reports_database_connectivity(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.get_json()

    assert payload["status"] == "ok"
    assert payload["database"]["status"] == "connected"
    assert payload["database"]["dialect"] == "sqlite"


def test_schemas_are_seeded(client):
    response = client.get("/api/schemas")
    assert response.status_code == 200
    payload = response.get_json()

    names = [schema["name"] for schema in payload["schemas"]]
    assert names == ["Customer Contacts", "Product Inventory"]
    customer = next(schema for schema in payload["schemas"] if schema["name"] == "Customer Contacts")
    assert [field["name"] for field in customer["fields"]] == [
        "full_name",
        "email",
        "phone",
        "company",
        "plan_tier",
    ]


def test_create_custom_schema_and_reject_duplicates(client):
    payload = {
        "name": "Subscription Events",
        "description": "Billing lifecycle events",
        "fields": [
            {"name": "customer_email", "type": "email", "required": True},
            {"name": "started_on", "type": "date", "required": True},
            {"name": "active", "type": "boolean", "required": False},
            {
                "name": "tier",
                "type": "string",
                "required": True,
                "allowed_values": ["basic", "plus"],
            },
        ],
    }
    response = client.post("/api/schemas", json=payload)
    assert response.status_code == 201
    schema = response.get_json()["schema"]
    assert schema["name"] == "Subscription Events"
    assert schema["fields"][0]["type"] == "email"

    duplicate = client.post("/api/schemas", json=payload)
    assert duplicate.status_code == 409
    assert duplicate.get_json()["code"] == "schema_name_conflict"


def test_create_schema_validates_regex_and_unknown_targets(client):
    bad_regex = client.post(
        "/api/schemas",
        json={
            "name": "Broken",
            "fields": [{"name": "code", "type": "string", "regex": "["}],
        },
    )
    assert bad_regex.status_code == 422
    assert bad_regex.get_json()["code"] == "validation_error"

    unknown_target = client.post(
        "/api/schemas",
        json={
            "name": "Broken 2",
            "fields": [{"name": "code", "type": "uuid"}],
        },
    )
    assert unknown_target.status_code == 422


def test_upload_and_validation_flow(client):
    schema = schema_by_name(client, "Customer Contacts")
    upload = upload_sample(client, schema["id"])
    assert upload.status_code == 201
    upload_payload = upload.get_json()

    assert upload_payload["row_count"] == 10
    assert "Lead Source" in upload_payload["source_columns"]
    assert len(upload_payload["preview"]) == 10
    assert upload_payload["job"]["status"] == "uploaded"
    assert upload_payload["job"]["invalid_rows"] == 0

    job_id = upload_payload["job_id"]
    validation = client.post(
        f"/api/imports/{job_id}/validate",
        json={"mapping": CUSTOMER_MAPPING},
    )
    assert validation.status_code == 200
    payload = validation.get_json()

    assert payload["summary"]["total_rows"] == 10
    assert payload["summary"]["valid_rows"] == 5
    assert payload["summary"]["invalid_rows"] == 5
    assert payload["summary"]["status"] == "validated"
    assert payload["summary"]["unmapped_required_fields"] == []
    assert {entry["field"]: entry["count"] for entry in payload["summary"]["errors_by_field"]} == {
        "plan_tier": 2,
        "full_name": 1,
        "email": 1,
        "phone": 1,
    }

    rows_by_email = {row["raw_data"].get("Email Address"): row for row in payload["rows"]}
    grace = rows_by_email["grace.hopper[at]navy.mil"]
    assert grace["is_valid"] is False
    assert grace["errors"][0]["message"] == "Invalid email format"

    ada = rows_by_email["ada@analytical.io"]
    assert ada["is_valid"] is True
    assert ada["mapped_data"]["email"] == "ada@analytical.io"
    assert ada["errors"] == []


def test_inline_fix_revalidates_row_and_updates_job_counts(client):
    job_id, validation_payload = _validated_customer_job(client)
    grace = next(
        row
        for row in validation_payload["rows"]
        if row["raw_data"].get("Email Address") == "grace.hopper[at]navy.mil"
    )

    response = client.patch(
        f"/api/imports/{job_id}/rows/{grace['id']}",
        json={"target_field": "email", "value": "grace.hopper@navy.mil"},
    )
    assert response.status_code == 200, response.get_json()
    payload = response.get_json()

    assert payload["row"]["is_valid"] is True
    assert payload["row"]["errors"] == []
    assert payload["row"]["mapped_data"]["email"] == "grace.hopper@navy.mil"
    assert payload["row"]["raw_data"]["Email Address"] == "grace.hopper@navy.mil"
    assert payload["job"]["valid_rows"] == 6
    assert payload["job"]["invalid_rows"] == 4
    assert {entry["field"]: entry["count"] for entry in payload["summary"]["errors_by_field"]} == {
        "plan_tier": 2,
        "full_name": 1,
        "phone": 1,
    }


def test_inline_fix_using_source_column(client):
    job_id, validation_payload = _validated_customer_job(client)
    margaret = next(
        row
        for row in validation_payload["rows"]
        if row["raw_data"].get("Email Address") == "margaret@mit.edu"
    )

    response = client.patch(
        f"/api/imports/{job_id}/rows/{margaret['id']}",
        json={"source_column": "Phone Number", "value": "+1 617 555 0100"},
    )
    assert response.status_code == 200
    assert response.get_json()["row"]["is_valid"] is True


def test_patch_rejects_unmapped_target_and_unknown_row(client):
    job_id, validation_payload = _validated_customer_job(client)
    row = validation_payload["rows"][0]

    unmapped = client.patch(
        f"/api/imports/{job_id}/rows/{row['id']}",
        json={"target_field": "not_a_field", "value": "x"},
    )
    assert unmapped.status_code == 400
    assert unmapped.get_json()["code"] == "target_field_not_mapped"

    missing = client.patch(
        f"/api/imports/{job_id}/rows/999999",
        json={"target_field": "email", "value": "x@example.com"},
    )
    assert missing.status_code == 404


def test_validation_rejects_invalid_mapping(client):
    schema = schema_by_name(client, "Customer Contacts")
    job_id = upload_sample(client, schema["id"]).get_json()["job_id"]

    unknown_source = client.post(
        f"/api/imports/{job_id}/validate",
        json={"mapping": {"email": "Not A Column"}},
    )
    assert unknown_source.status_code == 400
    assert "unknown_source_columns" in unknown_source.get_json()["details"]

    duplicate_source = client.post(
        f"/api/imports/{job_id}/validate",
        json={"mapping": {"full_name": "Full Name", "email": "Full Name"}},
    )
    assert duplicate_source.status_code == 400
    assert "duplicate_source_columns" in duplicate_source.get_json()["details"]

    unknown_target = client.post(
        f"/api/imports/{job_id}/validate",
        json={"mapping": {"nope": "Full Name"}},
    )
    assert unknown_target.status_code == 400
    assert "unknown_target_fields" in unknown_target.get_json()["details"]


def test_validation_reports_unmapped_required_fields(client):
    schema = schema_by_name(client, "Customer Contacts")
    job_id = upload_sample(client, schema["id"]).get_json()["job_id"]

    response = client.post(
        f"/api/imports/{job_id}/validate",
        json={"mapping": {"email": "Email Address"}},
    )
    assert response.status_code == 200
    summary = response.get_json()["summary"]
    assert summary["unmapped_required_fields"] == ["full_name", "plan_tier"]
    assert summary["invalid_rows"] == 10


def test_validation_pagination(client):
    job_id, _ = _validated_customer_job(client)

    response = client.post(
        f"/api/imports/{job_id}/validate?page=2&page_size=3",
        json={"mapping": CUSTOMER_MAPPING},
    )
    assert response.status_code == 200
    payload = response.get_json()
    assert len(payload["rows"]) == 3
    assert payload["pagination"] == {
        "page": 2,
        "page_size": 3,
        "total": 10,
        "total_pages": 4,
    }
    assert payload["summary"]["total_rows"] == 10


def test_export_json_and_csv(client):
    job_id, _ = _validated_customer_job(client)

    json_export = client.get(f"/api/imports/{job_id}/export?format=json&only_valid=true")
    assert json_export.status_code == 200
    assert "attachment" in json_export.headers["Content-Disposition"]
    assert "customer_contacts_messy_export.json" in json_export.headers["Content-Disposition"]
    records = json.loads(json_export.data)
    assert len(records) == 5
    assert all(record["email"] is not None for record in records)
    assert list(records[0]) == ["full_name", "email", "phone", "company", "plan_tier"]

    csv_export = client.get(f"/api/imports/{job_id}/export?format=csv&only_valid=false")
    assert csv_export.status_code == 200
    rows = list(csv.DictReader(io.StringIO(csv_export.data.decode("utf-8"))))
    assert len(rows) == 10
    assert {"_row_number", "_is_valid", "_errors"} <= set(rows[0])
    assert sum(row["_is_valid"] == "True" for row in rows) == 5


def test_export_requires_validation_and_valid_format(client):
    schema = schema_by_name(client, "Customer Contacts")
    job_id = upload_sample(client, schema["id"]).get_json()["job_id"]

    not_validated = client.get(f"/api/imports/{job_id}/export?format=json")
    assert not_validated.status_code == 409
    assert not_validated.get_json()["code"] == "job_not_validated"

    _validated_customer_job(client)
    bad_format = client.get(f"/api/imports/{job_id}/export?format=xml")
    assert bad_format.status_code == 400


def test_upload_rejects_unsupported_files_and_missing_schema(client):
    schema = schema_by_name(client, "Customer Contacts")

    unsupported = client.post(
        "/api/imports/upload",
        data={"schema_id": str(schema["id"]), "file": (io.BytesIO(b"a,b\n1,2\n"), "notes.txt")},
        content_type="multipart/form-data",
    )
    assert unsupported.status_code == 400
    assert unsupported.get_json()["code"] == "unsupported_file_type"

    missing_schema = client.post(
        "/api/imports/upload",
        data={"file": (io.BytesIO(b"a,b\n1,2\n"), "notes.csv")},
        content_type="multipart/form-data",
    )
    assert missing_schema.status_code == 400

    unknown_schema = upload_sample(client, 999999)
    assert unknown_schema.status_code == 404


def test_product_inventory_sample_flags_all_expected_errors(client):
    schema = schema_by_name(client, "Product Inventory")
    upload = upload_sample(client, schema["id"], "product_inventory_messy.csv")
    assert upload.status_code == 201
    job_id = upload.get_json()["job_id"]

    mapping = {
        "sku": "SKU",
        "name": "Product Name",
        "price": "Unit Price",
        "stock_qty": "Stock Quantity",
        "category": "Category",
    }
    response = client.post(f"/api/imports/{job_id}/validate", json={"mapping": mapping})
    assert response.status_code == 200
    summary = response.get_json()["summary"]

    assert summary["total_rows"] == 11
    assert summary["valid_rows"] == 4
    assert summary["invalid_rows"] == 7
    errors_by_field = {entry["field"]: entry["count"] for entry in summary["errors_by_field"]}
    assert errors_by_field["sku"] == 2
    assert errors_by_field["name"] == 1
    assert errors_by_field["price"] == 1
    assert errors_by_field["stock_qty"] == 2
    assert errors_by_field["category"] == 1
