import os
import tempfile
import unittest
import json
from unittest.mock import patch
from pathlib import Path

class EcoGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        os.environ["DATABASE_PATH"]=str(Path(cls.tmp.name)/"test.db")
        os.environ["ADMIN_API_KEY"]="test-admin-key"
        import app as module
        cls.app=module.app
        cls.app.config["TESTING"]=True
        cls.client=cls.app.test_client()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_health_and_pages(self):
        self.assertEqual(self.client.get("/api/health").status_code,200)
        for page in ("","dashboard","india","india-water","air","heat","water","risk","map","reports","about"):
            self.assertEqual(self.client.get("/"+page).status_code,200)

    def test_dashboard_and_analysis(self):
        self.assertEqual(self.client.get("/api/dashboard").status_code,200)
        for kind in ("air","heat","water","risk"):
            self.assertEqual(self.client.get("/api/analysis/"+kind).status_code,200)

    def test_reading_crud_and_validation(self):
        loc=self.client.get("/api/locations").get_json()[0]
        bad=self.client.post("/api/readings",json={"location_id":loc["id"],"source":"measured"})
        self.assertEqual(bad.status_code,400)
        bad_time=self.client.post("/api/readings",json={"location_id":loc["id"],"source":"measured","aqi":60,"recorded_at":"not-a-date"})
        self.assertEqual(bad_time.status_code,400)
        created=self.client.post("/api/readings",json={"location_id":loc["id"],"source":"measured","aqi":55,"temp":31,"humidity":60})
        self.assertEqual(created.status_code,201)
        rid=created.get_json()["id"]
        self.assertEqual(self.client.get(f"/api/readings/{rid}").status_code,200)
        self.assertEqual(self.client.put(f"/api/readings/{rid}",json={"aqi":70},headers={"X-Admin-Key":"test-admin-key"}).status_code,200)
        self.assertEqual(self.client.delete(f"/api/readings/{rid}",headers={"X-Admin-Key":"test-admin-key"}).status_code,200)
        self.assertEqual(self.client.get(f"/api/readings/{rid}").status_code,404)

    def test_admin_mutations_require_key(self):
        loc=self.client.get("/api/locations").get_json()[0]
        created=self.client.post("/api/readings",json={"location_id":loc["id"],"source":"demo","aqi":45})
        rid=created.get_json()["id"]
        self.assertEqual(self.client.delete(f"/api/readings/{rid}").status_code,403)
        self.assertEqual(self.client.delete(f"/api/readings/{rid}",headers={"X-Admin-Key":"test-admin-key"}).status_code,200)

    def test_security_headers(self):
        response=self.client.get("/api/health")
        self.assertEqual(response.headers.get("X-Content-Type-Options"),"nosniff")
        self.assertEqual(response.headers.get("X-Frame-Options"),"DENY")

    def test_environmental_insights_include_provenance_and_freshness(self):
        response=self.client.get("/api/insights")
        self.assertEqual(response.status_code,200)
        data=response.get_json()
        self.assertEqual(data["totals"]["locations"],3)
        self.assertEqual(data["totals"]["locations_with_readings"],3)
        self.assertGreaterEqual(data["totals"]["demo_locations"],1)
        self.assertIn("not independently verified",data["note"])
        for item in data["locations"]:
            self.assertIn("data_completeness",item)
            self.assertIn("freshness",item)
            self.assertIn("source_status",item)
            self.assertIn("screening",item)

    def test_heat_warning_filter_validation(self):
        response=self.client.get("/api/india/heat-warnings?district="+("x"*81))
        self.assertEqual(response.status_code,400)

    def test_india_feed_requires_server_api_key(self):
        old=os.environ.pop("DATA_GOV_IN_API_KEY",None)
        try:
            response=self.client.get("/api/india/air-quality")
            self.assertEqual(response.status_code,503)
            self.assertIn("DATA_GOV_IN_API_KEY",response.get_json()["error"])
        finally:
            if old is not None: os.environ["DATA_GOV_IN_API_KEY"]=old

    def test_india_air_feed_normalizes_official_records(self):
        import app as module
        payload={"total":1,"records":[{"state":"Tamil Nadu","city":"Chennai","station":"Test Station","last_update":"27-12-2026 08:00","pollutant_id":"PM2.5","pollutant_min":"10","pollutant_max":"30","pollutant_avg":"20"}]}
        module._india_aqi_cache.update({"key":None,"expires":0,"payload":None})
        with patch.dict(os.environ,{"DATA_GOV_IN_API_KEY":"test-key"}):
            with patch("app.urlopen") as mocked:
                mocked.return_value.__enter__.return_value.read.return_value=json.dumps(payload).encode()
                response=self.client.get("/api/india/air-quality?state=Tamil%20Nadu")
        self.assertEqual(response.status_code,200)
        data=response.get_json()
        self.assertEqual(data["count"],1)
        self.assertEqual(data["records"][0]["average"],"20")
        self.assertIn("not independently validated",data["note"])

    def test_india_air_feed_rejects_unexpected_json_shape(self):
        import app as module
        module._india_aqi_cache.update({"key":None,"expires":0,"payload":None})
        with patch.dict(os.environ,{"DATA_GOV_IN_API_KEY":"test-key"}):
            with patch("app.urlopen") as mocked:
                mocked.return_value.__enter__.return_value.read.return_value=b'["unexpected"]'
                response=self.client.get("/api/india/air-quality")
        self.assertEqual(response.status_code,502)
        self.assertIn("unexpected response",response.get_json()["error"])

    def test_imd_heat_warnings_normalize_and_filter_districts(self):
        import app as module
        module._imd_warning_cache.update({"expires":0,"payload":None})
        payload=[{"District":"Chennai","Date":"27-12-2026","Day_1":"9,10","Day_2":"","Day_3":"","Day_4":"","Day_5":"","Day1_Color":"Red"}]
        with patch("app.urlopen") as mocked:
            mocked.return_value.__enter__.return_value.read.return_value=json.dumps(payload).encode()
            response=self.client.get("/api/india/heat-warnings?district=chen")
        self.assertEqual(response.status_code,200)
        data=response.get_json()
        self.assertEqual(data["count"],1)
        self.assertEqual(data["records"][0]["days"][0]["warnings"],["Heat wave","Hot day"])
        self.assertEqual(self.client.get("/api/india/heat-warnings?district=Delhi").get_json()["count"],0)

    def test_nwdp_water_dataset_is_filtered_and_labelled(self):
        import app as module
        module._nwdp_water_cache.pop("physical",None)
        csv_data=b"Station Name,Date,Turbidity\nAdyar,2024-05-01,2.1\nCooum,2024-06-01,8.4\n"
        with patch("app.urlopen") as mocked:
            mocked.return_value.__enter__.return_value.read.return_value=csv_data
            response=self.client.get("/api/india/water-quality?type=physical&station=adyar")
        self.assertEqual(response.status_code,200)
        data=response.get_json()
        self.assertEqual(data["state"],"Tamil Nadu")
        self.assertEqual(data["count"],1)
        self.assertEqual(data["records"][0]["Station Name"],"Adyar")
        self.assertIn("not live sensor",data["data_type"])
        self.assertIn("drinking-water safety",data["note"])
        self.assertEqual(data["page"],1)
        self.assertEqual(data["page_size"],100)
        self.assertEqual(self.client.get("/api/india/water-quality?type=physical&page=0").status_code,400)

    def test_nwdp_water_rejects_invalid_parameter_group(self):
        response=self.client.get("/api/india/water-quality?type=unknown")
        self.assertEqual(response.status_code,400)

    def test_report_crud(self):
        bad=self.client.post("/api/reports",json={"category":"Air pollution","location":"A","description":"short"})
        self.assertEqual(bad.status_code,400)
        created=self.client.post("/api/reports",json={"category":"Air pollution","location":"Adyar","description":"Smoke observed near the road junction."})
        self.assertEqual(created.status_code,201)
        rid=created.get_json()["id"]
        self.assertEqual(self.client.patch(f"/api/reports/{rid}",json={"status":"Under review"},headers={"X-Admin-Key":"test-admin-key"}).status_code,200)
        self.assertEqual(self.client.delete(f"/api/reports/{rid}",headers={"X-Admin-Key":"test-admin-key"}).status_code,200)

if __name__=="__main__":
    unittest.main()
