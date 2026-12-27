import os, sqlite3, math, secrets, hmac, csv, io
from pathlib import Path
from datetime import datetime, timezone, timedelta
from flask import Flask, g, jsonify, request, render_template
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from dotenv import load_dotenv

load_dotenv()
ROOT=Path(__file__).resolve().parent
DB=os.getenv("DATABASE_PATH",str(ROOT/"instance"/"ecoguard.db"))
Path(DB).parent.mkdir(parents=True,exist_ok=True)
app=Flask(__name__)
production=os.getenv("APP_ENV","development").lower()=="production"
secret_key=os.getenv("SECRET_KEY")
if production and not secret_key:
    raise RuntimeError("SECRET_KEY must be configured in production.")
app.config.update(
    SECRET_KEY=secret_key or secrets.token_hex(32),
    MAX_CONTENT_LENGTH=1_000_000,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=production,
)

def admin_authorized():
    expected=os.getenv("ADMIN_API_KEY","")
    supplied=request.headers.get("X-Admin-Key","")
    return bool(expected and supplied and hmac.compare_digest(expected,supplied))

@app.after_request
def add_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options","nosniff")
    response.headers.setdefault("X-Frame-Options","DENY")
    response.headers.setdefault("Referrer-Policy","strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy","camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Content-Security-Policy",\
        "default-src 'self'; script-src 'self' https://cdn.jsdelivr.net https://unpkg.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://unpkg.com; "
        "font-src 'self' https://fonts.gstatic.com; img-src 'self' data: https://*.tile.openstreetmap.org https://unpkg.com; "
        "connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'")
    return response
PAGES=("home","dashboard","india","india-water","air","heat","water","risk","map","reports","about")

def conn():
    if "db" not in g:
        g.db=sqlite3.connect(DB); g.db.row_factory=sqlite3.Row
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db

@app.teardown_appcontext
def close_db(exc=None):
    db=g.pop("db",None)
    if db: db.close()

def category_aqi(v):
    if v is None:return "Unknown"
    return "Good" if v<=50 else "Moderate" if v<=100 else "Unhealthy for sensitive groups" if v<=150 else "Unhealthy" if v<=200 else "Very unhealthy" if v<=300 else "Hazardous"

def init_db():
    db=sqlite3.connect(DB); db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS locations(id INTEGER PRIMARY KEY,name TEXT NOT NULL,lat REAL,lon REAL,description TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS readings(id INTEGER PRIMARY KEY,location_id INTEGER NOT NULL,source TEXT NOT NULL,recorded_at TEXT NOT NULL,aqi REAL,temp REAL,humidity REAL,ph REAL,turbidity REAL,pm25 REAL,pm10 REAL,notes TEXT DEFAULT '',FOREIGN KEY(location_id) REFERENCES locations(id) ON DELETE CASCADE);
    CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY,category TEXT NOT NULL,location TEXT NOT NULL,description TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'Received',created_at TEXT NOT NULL);
    """)
    if db.execute("SELECT COUNT(*) FROM locations").fetchone()[0]==0:
        locs=[("Adyar, Chennai",13.0067,80.2570),("Velachery, Chennai",12.9815,80.2180),("Tambaram, Chennai",12.9249,80.1000)]
        db.executemany("INSERT INTO locations(name,lat,lon) VALUES(?,?,?)",locs)
        now=datetime.now(timezone.utc)
        for i,(aqi,temp,hum,ph,turb,pm25,pm10) in enumerate([(82,33.2,62,7.1,2.4,24,48),(116,36.8,54,6.8,3.1,38,72),(67,34.1,59,7.4,1.8,19,41)],1):
            for h in range(6,0,-1):
                db.execute("INSERT INTO readings(location_id,source,recorded_at,aqi,temp,humidity,ph,turbidity,pm25,pm10,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(i,"demo",(now-timedelta(hours=h*4)).isoformat(),aqi,temp,hum,ph,turb,pm25,pm10,"Illustrative demo data; not a live sensor reading"))
    db.commit(); db.close()

def risk(row):
    parts=[]; why=[]
    if row["aqi"] is not None: parts.append((min(100,row["aqi"]/300*100),.4)); why.append(f"AQI {row['aqi']:g} ({category_aqi(row['aqi'])}).")
    if row["temp"] is not None: parts.append((min(100,max(0,(row["temp"]-20)/25*100)),.35)); why.append(f"Temperature {row['temp']:g}°C.")
    if row["ph"] is not None and row["turbidity"] is not None:
        w=(min(100,abs(row["ph"]-7)/2*100)+min(100,row["turbidity"]/10*100))/2
        parts.append((w,.25)); why.append("pH and turbidity are limited indicators, not a drinking-water safety test.")
    score=round(sum(v*w for v,w in parts)/sum(w for _,w in parts),1) if parts else None
    label=("Insufficient data" if score is None else "Low" if score<30 else "Moderate" if score<55 else "Elevated" if score<75 else "High")
    return {"score":score,"classification":label,"explanations":why,"method":"Transparent weighted screening heuristic: air 40%, heat 35%, water indicators 25% when available. Not machine learning, diagnosis or official alert. Missing indicators are excluded and remaining weights are normalized."}

@app.get("/")
def home(): return render_template("page.html",page="home",page_title="Environmental intelligence for healthier communities")
@app.get("/<page>")
def pages(page):
    if page not in PAGES:return "Not found",404
    return render_template("page.html",page=page,page_title=page.title()+" | ECOGUARD AI")

@app.get("/api/health")
def health(): conn().execute("SELECT 1"); return jsonify(status="ok",database="connected")
@app.get("/api/locations")
def get_locations(): return jsonify([dict(r) for r in conn().execute("SELECT * FROM locations ORDER BY name")])

@app.route("/api/readings",methods=["GET","POST"])
def readings():
    db=conn()
    if request.method=="GET":
        limit=min(500,max(1,request.args.get("limit",100,type=int)))
        rows=db.execute("SELECT r.*,l.name location_name,l.lat,l.lon FROM readings r JOIN locations l ON l.id=r.location_id ORDER BY recorded_at DESC,id DESC LIMIT ?",(limit,)).fetchall()
        return jsonify([dict(r) for r in rows])
    d=request.get_json(silent=True) or {}
    try:
        loc=int(d.get("location_id")); source=d.get("source","measured")
        if source not in ("demo","measured","community"): raise ValueError("Choose demo, measured or community as the source.")
        if not db.execute("SELECT id FROM locations WHERE id=?",(loc,)).fetchone():return jsonify(error="Location not found."),404
        fields=("aqi","temp","humidity","ph","turbidity","pm25","pm10")
        vals={k:(None if d.get(k) in (None,"") else float(d[k])) for k in fields}
        if all(v is None for v in vals.values()):raise ValueError("Enter at least one environmental measurement.")
        limits={"aqi":500,"temp":80,"humidity":100,"ph":14,"turbidity":10000,"pm25":2000,"pm10":5000}
        for k,v in vals.items():
            if v is not None and (not math.isfinite(v) or v<0 or v>limits[k] or (k=="ph" and v==0)):raise ValueError(f"Invalid value for {k}.")
        stamp=d.get("recorded_at") or datetime.now(timezone.utc).isoformat()
        datetime.fromisoformat(stamp.replace("Z","+00:00"))
    except (ValueError,TypeError) as e:return jsonify(error=str(e)),400
    cur=db.execute("INSERT INTO readings(location_id,source,recorded_at,aqi,temp,humidity,ph,turbidity,pm25,pm10,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?)",(loc,source,stamp,*[vals[k] for k in fields],str(d.get("notes",""))[:500]))
    db.commit();return jsonify(id=cur.lastrowid,message="Reading saved"),201

@app.route("/api/readings/<int:rid>",methods=["GET","PUT","DELETE"])
def reading_item(rid):
    db=conn(); row=db.execute("SELECT * FROM readings WHERE id=?",(rid,)).fetchone()
    if request.method=="GET":return (jsonify(dict(row)),200) if row else (jsonify(error="Not found"),404)
    if not row:return jsonify(error="Not found"),404
    if request.method in ("PUT","DELETE") and not admin_authorized():
        return jsonify(error="Admin authorization required."),403
    if request.method=="DELETE":db.execute("DELETE FROM readings WHERE id=?",(rid,));db.commit();return jsonify(message="Deleted")
    d=request.get_json(silent=True) or {}; allowed=("aqi","temp","humidity","ph","turbidity","pm25","pm10","notes")
    updates={k:d[k] for k in allowed if k in d}
    if not updates:return jsonify(error="No editable fields supplied"),400
    for k in set(updates)&set(allowed[:-1]):
        try:
            v=float(updates[k]); limit={"aqi":500,"temp":80,"humidity":100,"ph":14,"turbidity":10000,"pm25":2000,"pm10":5000}[k]
            if not math.isfinite(v) or v<0 or v>limit or (k=="ph" and v==0):raise ValueError()
            updates[k]=v
        except (ValueError,TypeError):return jsonify(error=f"Invalid {k}"),400
    updates["notes"]=str(updates["notes"])[:500] if "notes" in updates else row["notes"]
    db.execute("UPDATE readings SET "+",".join(k+"=?" for k in updates)+" WHERE id=?",(*updates.values(),rid));db.commit()
    return jsonify(message="Updated")

@app.get("/api/dashboard")
def dashboard():
    db=conn();latest=db.execute("SELECT r.*,l.name location_name FROM readings r JOIN locations l ON l.id=r.location_id ORDER BY recorded_at DESC,id DESC LIMIT 1").fetchone()
    if not latest:return jsonify(error="No readings available"),404
    return jsonify(latest=dict(latest),risk=risk(latest),history=[dict(x) for x in db.execute("SELECT * FROM readings WHERE location_id=? ORDER BY recorded_at DESC LIMIT 24",(latest["location_id"],))][::-1],reading_count=db.execute("SELECT COUNT(*) FROM readings").fetchone()[0],report_count=db.execute("SELECT COUNT(*) FROM reports").fetchone()[0])

@app.get("/api/insights")
def insights():
    """Summarize data coverage and provenance without treating labels as verification."""
    db=conn()
    locations=db.execute("SELECT * FROM locations ORDER BY name").fetchall()
    now=datetime.now(timezone.utc)
    summaries=[]
    for location in locations:
        row=db.execute(
            "SELECT * FROM readings WHERE location_id=? ORDER BY recorded_at DESC,id DESC LIMIT 1",
            (location["id"],)
        ).fetchone()
        if not row:
            summaries.append({
                "location_id":location["id"],"location_name":location["name"],
                "latest":None,"source_status":"No readings","data_completeness":0,
                "available_indicators":[],"missing_indicators":["aqi","temp","humidity","ph","turbidity","pm25","pm10"],
                "age_hours":None,"freshness":"No data","screening":None
            })
            continue
        available=[key for key in ("aqi","temp","humidity","ph","turbidity","pm25","pm10") if row[key] is not None]
        missing=[key for key in ("aqi","temp","humidity","ph","turbidity","pm25","pm10") if row[key] is None]
        try:
            recorded=datetime.fromisoformat(row["recorded_at"].replace("Z","+00:00"))
            if recorded.tzinfo is None: recorded=recorded.replace(tzinfo=timezone.utc)
            age_hours=round(max(0,(now-recorded.astimezone(timezone.utc)).total_seconds())/3600,1)
            freshness="Recent" if age_hours<=24 else "Aging" if age_hours<=48 else "Stale"
        except (ValueError,TypeError,AttributeError):
            age_hours=None
            freshness="Timestamp unavailable"
        source_status={
            "demo":"Illustrative demo data",
            "community":"Community-submitted; unverified",
            "measured":"Labelled measured; source not independently verified"
        }.get(row["source"],"Unknown source")
        summaries.append({
            "location_id":location["id"],"location_name":location["name"],
            "latest":{"id":row["id"],"recorded_at":row["recorded_at"],"source":row["source"]},
            "source_status":source_status,"data_completeness":round(len(available)/7*100),
            "available_indicators":available,"missing_indicators":missing,
            "age_hours":age_hours,"freshness":freshness,"screening":risk(row)
        })
    return jsonify(
        generated_at=now.isoformat(),
        locations=summaries,
        totals={
            "locations":len(summaries),
            "locations_with_readings":sum(1 for item in summaries if item["latest"]),
            "demo_locations":sum(1 for item in summaries if item["latest"] and item["latest"]["source"]=="demo"),
            "stale_locations":sum(1 for item in summaries if item["freshness"]=="Stale"),
            "no_data_locations":sum(1 for item in summaries if item["latest"] is None)
        },
        note="Freshness is calculated from the stored timestamp. Source labels are user-supplied and are not independently verified. Screening scores are heuristic summaries, not official alerts."
    )


# Official India-wide air-quality dataset published by CPCB through data.gov.in.
# A free data.gov.in API key is required; never expose it to browser JavaScript.
INDIA_AQI_RESOURCE="3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69"
_india_aqi_cache={"key":None,"expires":0,"payload":None}

@app.get("/api/india/air-quality")
def india_air_quality():
    api_key=os.getenv("DATA_GOV_IN_API_KEY","").strip()
    if not api_key:
        return jsonify(error="India-wide official air-quality feed is not configured yet. Add DATA_GOV_IN_API_KEY in the hosting environment."),503
    state=request.args.get("state","").strip()
    city=request.args.get("city","").strip()
    if len(state)>80 or len(city)>80:
        return jsonify(error="State and city filters must be 80 characters or fewer."),400
    cache_key=(state.casefold(),city.casefold())
    now=__import__("time").time()
    if _india_aqi_cache["key"]==cache_key and _india_aqi_cache["expires"]>now:
        return jsonify(_india_aqi_cache["payload"])
    params={"api-key":api_key,"format":"json","limit":1000,"offset":0}
    if state: params["filters[state]"]=state.replace(" ","_")
    if city: params["filters[city]"]=city
    url="https://api.data.gov.in/resource/"+INDIA_AQI_RESOURCE+"?"+urlencode(params)
    try:
        req=Request(url,headers={"User-Agent":"ECOGUARD-AI/1.0","Accept":"application/json"})
        with urlopen(req,timeout=12) as response:
            payload=__import__("json").loads(response.read().decode("utf-8"))
        if not isinstance(payload,dict):
            raise ValueError("Unexpected data.gov.in response format")
        records=payload.get("records",[])
        if not isinstance(records,list): raise ValueError("Unexpected records format")
        normalized=[]
        for item in records:
            normalized.append({
                "state":item.get("state"),
                "city":item.get("city"),
                "station":item.get("station"),
                "last_update":item.get("last_update"),
                "pollutant":item.get("pollutant_id"),
                "minimum":item.get("pollutant_min"),
                "maximum":item.get("pollutant_max"),
                "average":item.get("pollutant_avg")
            })
        result={
            "source":"Central Pollution Control Board via data.gov.in",
            "source_url":"https://data.gov.in/catalog/real-time-air-quality-index",
            "data_type":"Station-level pollutant measurements; pollutant averages are not the same as the official composite AQI.",
            "filters":{"state":state or "All India","city":city or "All cities"},
            "total":payload.get("total",len(normalized)),
            "count":len(normalized),
            "records":normalized,
            "retrieved_at":datetime.now(timezone.utc).isoformat(),
            "note":"Availability and update times vary by monitoring station. Values are reproduced from the source and are not independently validated by ECOGUARD AI."
        }
        _india_aqi_cache.update({"key":cache_key,"expires":now+300,"payload":result})
        return jsonify(result)
    except HTTPError as exc:
        return jsonify(error="The data.gov.in service rejected the request (HTTP "+str(exc.code)+"). Check the API key and request limits."),502
    except (URLError,TimeoutError):
        return jsonify(error="The official data service is temporarily unreachable. Please try again later."),502
    except (ValueError,KeyError,TypeError):
        return jsonify(error="The official data service returned an unexpected response."),502

# Official IMD district-wise warning feed. Network access may require IMD portal approval.
_imd_warning_cache={"expires":0,"payload":None}

@app.get("/api/india/heat-warnings")
def india_heat_warnings():
    district=request.args.get("district","").strip()
    if len(district)>80: return jsonify(error="District filter must be 80 characters or fewer."),400
    now=__import__("time").time()
    if _imd_warning_cache["payload"] is None or _imd_warning_cache["expires"]<=now:
        try:
            req=Request("https://api.imd.gov.in/api/v1/districtwarning",headers={"User-Agent":"ECOGUARD-AI/1.0","Accept":"application/json"})
            with urlopen(req,timeout=12) as response: raw=__import__("json").loads(response.read().decode("utf-8"))
            records=raw if isinstance(raw,list) else raw.get("data",raw.get("records",[]))
            if not isinstance(records,list): raise ValueError("Unexpected IMD response format")
            normalized=[]
            for item in records:
                if not isinstance(item,dict): continue
                days=[]
                for n in range(1,6):
                    codes=[c.strip() for c in str(item.get("Day_"+str(n),"")).split(",") if c.strip()]
                    labels=[]
                    for code in codes:
                        labels.append({"9":"Heat wave","10":"Hot day","11":"Warm night","2":"Heavy rain","4":"Thunderstorm / lightning","5":"Hailstorm","6":"Dust storm","8":"Strong surface winds","16":"Very heavy rain","17":"Extremely heavy rain"}.get(code,"Other / no coded warning"))
                    days.append({"day":n,"codes":codes,"warnings":labels,"color":item.get("Day"+str(n)+"_Color")})
                normalized.append({"district":item.get("District"),"date":item.get("Date"),"state_id":item.get("Obj_id"),"days":days})
            _imd_warning_cache.update({"payload":normalized,"expires":now+600})
        except HTTPError as exc: return jsonify(error="IMD service returned HTTP "+str(exc.code)+". IMD access may require portal approval or network allow-listing."),502
        except (URLError,TimeoutError): return jsonify(error="IMD warning service is unreachable from this server. Check IMD API access and network allow-listing."),502
        except (ValueError,TypeError,KeyError): return jsonify(error="IMD returned an unexpected warning response."),502
    rows=_imd_warning_cache["payload"]
    if district: rows=[r for r in rows if district.casefold() in str(r.get("district") or "").casefold()]
    return jsonify(source="India Meteorological Department",source_url="https://api.imd.gov.in/public/api_reference.html",data_type="Official district-wise weather warnings",retrieved_at=datetime.now(timezone.utc).isoformat(),count=len(rows),records=rows,note="Check issue date and validity with IMD. ECOGUARD AI does not generate these warnings.")

# CPCB surface-water CSV resources published by NWDP for Tamil Nadu (2021-2025).
# These are periodic manual observations, not live sensor readings.
NWDP_WATER_RESOURCES={
    "physical":"https://nwdp.nwic.gov.in/dataset/c547abaa-fbdc-4f46-b152-dc023be0c75c/resource/d44ae053-9b0f-420b-8851-f9ad67f1b0b5/download/swq_physical_parameter_manual_cpcb_tn_2021_2025.csv",
    "chemical":"https://nwdp.nwic.gov.in/dataset/d54d7702-d21f-408f-8dc0-2665bde47201/resource/acc41e2e-3da2-43d2-8e6a-0081cc64392a/download/swq_chemical_parameter_manual_cpcb_tn_2021_2025.csv",
    "biological":"https://nwdp.nwic.gov.in/dataset/e97bcc1b-895e-4eb9-a826-09d52f7b5ca0/resource/38d272b1-9f88-41d7-ac60-843bf0b447aa/download/swq_biological_parameter_manual_cpcb_tn_2021_2025.csv"
}
_nwdp_water_cache={}

def _water_key(value):
    return "".join(ch.lower() for ch in str(value or "") if ch.isalnum())

@app.get("/api/india/water-quality")
def india_water_quality():
    kind=request.args.get("type","physical").strip().lower()
    station=request.args.get("station","").strip()
    if kind not in NWDP_WATER_RESOURCES:
        return jsonify(error="Choose physical, chemical or biological parameters."),400
    if len(station)>100:
        return jsonify(error="Station filter must be 100 characters or fewer."),400
    now=__import__("time").time()
    cached=_nwdp_water_cache.get(kind)
    if not cached or cached["expires"]<=now:
        try:
            req=Request(NWDP_WATER_RESOURCES[kind],headers={"User-Agent":"ECOGUARD-AI/1.0","Accept":"text/csv,*/*"})
            with urlopen(req,timeout=20) as response:
                raw=response.read(8_000_001)
            if len(raw)>8_000_000:
                return jsonify(error="The NWDP dataset is larger than the current safe download limit. Use the official portal download."),502
            decoded=raw.decode("utf-8-sig")
            reader=csv.DictReader(io.StringIO(decoded))
            if not reader.fieldnames:
                raise ValueError("Missing CSV headers")
            rows=[]
            for row in reader:
                clean={str(k or "").strip():str(v or "").strip() for k,v in row.items() if k is not None}
                if any(clean.values()):
                    rows.append(clean)
                if len(rows)>=10000: break
            if not rows:
                raise ValueError("No dataset records")
            cached={"rows":rows,"fields":reader.fieldnames,"expires":now+900}
            _nwdp_water_cache[kind]=cached
        except HTTPError as exc:
            return jsonify(error="NWDP returned HTTP "+str(exc.code)+". Open the official dataset page to check availability."),502
        except (URLError,TimeoutError):
            return jsonify(error="NWDP is temporarily unreachable from this server. The official download links remain available."),502
        except (UnicodeDecodeError,csv.Error,ValueError):
            return jsonify(error="NWDP returned an unexpected CSV format. Use the official portal download."),502
    rows=cached["rows"]
    if station:
        needle=_water_key(station)
        rows=[r for r in rows if any(needle in _water_key(v) for k,v in r.items() if any(t in _water_key(k) for t in ("station","location","river","site","district","place")))]
    total_matching=len(rows)
    page=request.args.get("page",1,type=int)
    if page is None or page<1 or page>10000:
        return jsonify(error="Page must be between 1 and 10000."),400
    page_size=100
    total_pages=max(1,(total_matching+page_size-1)//page_size)
    if page>total_pages:
        return jsonify(error="Requested page is outside the available results.",page=page,total_pages=total_pages),404
    start=(page-1)*page_size
    result_rows=rows[start:start+page_size]
    return jsonify(
        source="Central Pollution Control Board via National Water Data Portal",
        source_url="https://nwdp.nwic.gov.in/en/dataset/surface-water-quality-manual-"+kind+"-parameters-cpcb",
        data_type="Historical manual surface-water monitoring dataset (2021-2025); not live sensor data.",
        state="Tamil Nadu",parameter_group=kind,
        fields=cached["fields"],count=len(result_rows),total_matching=total_matching,
        page=page,page_size=page_size,total_pages=total_pages,
        records=result_rows,retrieved_at=datetime.now(timezone.utc).isoformat(),
        note="Values are published by CPCB/NWDP and reproduced without independent validation by ECOGUARD AI. Sampling frequency differs by parameter group. These records do not certify drinking-water safety."
    )

@app.get("/api/analysis/<kind>")
def analysis(kind):
    if kind not in ("air","heat","water","risk"):return jsonify(error="Unknown analysis"),404
    row=conn().execute("SELECT * FROM readings ORDER BY recorded_at DESC,id DESC LIMIT 1").fetchone()
    if not row:return jsonify(error="No readings available"),404
    d=dict(row)
    if kind=="air":return jsonify(value=d["aqi"],category=category_aqi(d["aqi"]),pm25=d["pm25"],pm10=d["pm10"],source=d["source"],explanation="AQI is a screening communication indicator. Follow local public-health guidance.")
    if kind=="heat":
        idx=d["temp"]+(d["humidity"] or 0)*.05 if d["temp"] is not None else None
        return jsonify(temperature_c=d["temp"],humidity=d["humidity"],heat_index_estimate=round(idx,1) if idx is not None else None,category="Caution" if idx and idx<32 else "High",source=d["source"],explanation="Simplified indicator, not an official heat-index calculation.")
    if kind=="water":return jsonify(ph=d["ph"],turbidity_ntu=d["turbidity"],source=d["source"],explanation="pH and turbidity alone cannot establish whether water is safe to drink; laboratory testing is required.")
    return jsonify(risk(row))

@app.route("/api/reports",methods=["GET","POST"])
def reports():
    db=conn()
    if request.method=="GET":return jsonify([dict(r) for r in db.execute("SELECT * FROM reports ORDER BY created_at DESC")])
    d=request.get_json(silent=True) or {};cat=str(d.get("category","")).strip();loc=str(d.get("location","")).strip();desc=str(d.get("description","")).strip()
    if cat not in ("Air pollution","Water concern","Excessive heat","Waste / dumping","Other"):return jsonify(error="Choose a valid category"),400
    if not loc or len(loc)>120:return jsonify(error="Enter a location (max 120 characters)"),400
    if not 10<=len(desc)<=1500:return jsonify(error="Description must be 10–1500 characters"),400
    now=datetime.now(timezone.utc).isoformat();cur=db.execute("INSERT INTO reports(category,location,description,created_at) VALUES(?,?,?,?)",(cat,loc,desc,now));db.commit()
    return jsonify(dict(db.execute("SELECT * FROM reports WHERE id=?",(cur.lastrowid,)).fetchone())),201
@app.route("/api/reports/<int:rid>",methods=["PATCH","DELETE"])
def report_item(rid):
    db=conn()
    if not admin_authorized():return jsonify(error="Admin authorization required."),403
    if request.method=="DELETE":cur=db.execute("DELETE FROM reports WHERE id=?",(rid,));db.commit();return (jsonify(message="Deleted"),200) if cur.rowcount else (jsonify(error="Not found"),404)
    status=(request.get_json(silent=True) or {}).get("status")
    if status not in ("Received","Under review","Resolved"):return jsonify(error="Invalid status"),400
    cur=db.execute("UPDATE reports SET status=? WHERE id=?",(status,rid));db.commit()
    return (jsonify(message="Updated"),200) if cur.rowcount else (jsonify(error="Not found"),404)

@app.errorhandler(404)
def missing(e):return jsonify(error="Not found"),404
init_db()
if __name__=="__main__":app.run(host="0.0.0.0",port=int(os.getenv("PORT",5000)),debug=False)
