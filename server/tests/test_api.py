import os
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.TemporaryDirectory()
os.environ["DATABASE_PATH"] = str(Path(_TMP.name) / "test.db")
os.environ["BANK_ADMIN_TOKEN"] = "test-bank-token"
os.environ.pop("OPENAI_API_KEY", None)

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


class ApiTests(unittest.TestCase):
    def test_health_reports_seed_bank(self):
        response = client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ok"])
        self.assertGreaterEqual(response.json()["question_count"], 1)

    def test_question_filter_returns_expected_grade_and_subject(self):
        response = client.get("/v1/questions", params={"grade": 5, "subject": "ریاضی"})
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["count"], len(body["items"]))
        self.assertTrue(all(q["grade"] == 5 and q["subject"] == "ریاضی" for q in body["items"]))

    def test_question_import_requires_admin_token(self):
        item = {
            "id": "test-question-1", "grade": 4, "subject": "علوم",
            "difficulty": "آسان", "type": "mcq", "question": "کدام گزینه درست است؟",
            "options": ["الف", "ب"], "answer": "الف"
        }
        self.assertEqual(client.post("/v1/questions/import", json=[item]).status_code, 401)
        response = client.post(
            "/v1/questions/import", json=[item],
            headers={"Authorization": "Bearer test-bank-token"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["imported"], 1)

    def test_mcq_requires_options(self):
        item = {
            "id": "test-question-invalid", "grade": 4, "subject": "علوم",
            "difficulty": "آسان", "type": "mcq", "question": "کدام گزینه درست است؟",
            "options": [], "answer": "الف"
        }
        response = client.post(
            "/v1/questions/import", json=[item],
            headers={"Authorization": "Bearer test-bank-token"}
        )
        self.assertEqual(response.status_code, 422)

    def test_account_register_login_and_cloud_sync(self):
        payload = {"username": "student_test_01", "password": "SecurePass123!"}
        registered = client.post("/v1/auth/register", json=payload)
        self.assertEqual(registered.status_code, 200)
        token = registered.json()["token"]
        headers = {"Authorization": f"Bearer {token}"}
        saved = client.put("/v1/account/data", json={"data": {"notes": [{"text": "test"}]}}, headers=headers)
        self.assertEqual(saved.status_code, 200)
        loaded = client.get("/v1/account/data", headers=headers)
        self.assertEqual(loaded.status_code, 200)
        self.assertEqual(loaded.json()["data"]["notes"][0]["text"], "test")
        logged_out = client.post("/v1/auth/logout", headers=headers)
        self.assertEqual(logged_out.status_code, 200)
        self.assertEqual(client.get("/v1/account/data", headers=headers).status_code, 401)
        logged_in = client.post("/v1/auth/login", json=payload)
        self.assertEqual(logged_in.status_code, 200)

    def test_account_requires_authentication(self):
        self.assertEqual(client.get("/v1/account/data").status_code, 401)

    def test_tutor_returns_clear_configuration_error(self):
        response = client.post("/v1/tutor", json={
            "grade": 5, "subject": "ریاضی", "question": "کسر چیست؟"
        })
        self.assertEqual(response.status_code, 503)


if __name__ == "__main__":
    unittest.main()
