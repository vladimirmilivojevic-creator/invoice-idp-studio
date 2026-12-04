"""Human review tasks: the queue, corrections, approval and rejection."""


def open_task(client, headers, filename):
    tasks = client.get("/api/review-tasks", headers=headers).json()
    return next(t for t in tasks if t["filename"] == filename)


def test_queue_lists_open_tasks_oldest_first(client, reviewer):
    tasks = client.get("/api/review-tasks", headers=reviewer).json()
    assert [t["filename"] for t in tasks] == [
        "inv-11-nordlicht.pdf",
        "inv-12-brueckner.pdf",
        "inv-15-elbstrand-copy.pdf",
    ]
    assert tasks[0]["reasons"][0].startswith("confidence 0.30 is below")
    done = client.get("/api/review-tasks?status=completed", headers=reviewer).json()
    assert done[0]["filename"] == "inv-06-cloudline.pdf" and done[0]["completed_by"] == "Jonas Weber"


def test_approve_with_a_correction(client, reviewer):
    task = open_task(client, reviewer, "inv-12-brueckner.pdf")
    response = client.post(
        f"/api/review-tasks/{task['id']}/complete",
        headers=reviewer,
        json={"decision": "approved", "fields": {"iban": "DE45 3704 0044 0935 1477 00"}, "comment": "Called supplier"},
    )
    assert response.status_code == 200, response.text
    done = response.json()
    assert done["status"] == "completed" and done["decision"] == "approved" and done["corrections"] == 1
    doc = client.get(f"/api/documents/{task['document_id']}", headers=reviewer).json()
    assert doc["status"] == "approved"
    assert doc["final_fields"]["iban"] == "DE45370400440935147700"
    assert doc["path"][-4:] == ["review_gateway", "merge_gateway", "post_to_erp", "invoice_booked"]
    again = client.post(f"/api/review-tasks/{task['id']}/complete", headers=reviewer, json={"decision": "approved"})
    assert again.status_code == 409


def test_reject_a_duplicate(client, reviewer):
    task = open_task(client, reviewer, "inv-15-elbstrand-copy.pdf")
    response = client.post(
        f"/api/review-tasks/{task['id']}/complete",
        headers=reviewer,
        json={"decision": "rejected", "comment": "Duplicate of ES-2026-10588"},
    )
    assert response.json()["decision"] == "rejected" and response.json()["corrections"] == 0
    doc = client.get(f"/api/documents/{task['document_id']}", headers=reviewer).json()
    assert doc["status"] == "rejected" and doc["path"][-1] == "invoice_rejected"
    assert client.get(f"/api/review-tasks/{task['id']}", headers=reviewer).json()["comment"].startswith("Duplicate")


def test_unknown_fields_and_missing_tasks(client, reviewer):
    task = open_task(client, reviewer, "inv-11-nordlicht.pdf")
    response = client.post(
        f"/api/review-tasks/{task['id']}/complete",
        headers=reviewer,
        json={"decision": "approved", "fields": {"shoeSize": 42}},
    )
    assert response.status_code == 400 and "shoeSize" in response.json()["detail"]
    assert client.get("/api/review-tasks/999", headers=reviewer).status_code == 404
    assert client.post("/api/review-tasks/1/complete", headers=reviewer, json={"decision": "maybe"}).status_code == 422
