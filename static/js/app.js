(()=>{const page=document.body.dataset.page,$=s=>document.querySelector(s);const api=async(url,opts={})=>{const r=await fetch(url,{headers:{"Content-Type":"application/json"},...opts});const d=await r.json();if(!r.ok)throw Error(d.error||"Request failed");return d};const fmt=(v,s="")=>v==null?"—":Number(v).toFixed(1)+s;const date=v=>new Date(v).toLocaleString();const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));let chart;
async function dashboard(){const d=await api("/api/dashboard"),x=d.latest;$("#m-aqi").textContent=fmt(x.aqi);$("#m-aqi-label").textContent=x.aqi==null?"No AQI value":x.source+" · latest";$("#m-temp").textContent=fmt(x.temp,"°C");$("#m-ph").textContent=fmt(x.ph);$("#m-risk").textContent=d.risk.score==null?"—":d.risk.score+"/100";$("#m-risk-label").textContent=d.risk.classification+" · screening only";$("#data-notice").textContent="Latest location: "+x.location_name+". Demo readings are illustrative and are not live sensor measurements.";$("#readings-body").innerHTML=d.history.slice().reverse().map(r=>'<tr><td>'+esc(x.location_name)+'</td><td>'+esc(r.source)+'</td><td>'+fmt(r.aqi)+'</td><td>'+fmt(r.temp,"°")+'</td><td>'+fmt(r.ph)+'</td><td>'+date(r.recorded_at)+'</td><td>Stored</td></tr>').join("");if(window.Chart){if(chart)chart.destroy();chart=new Chart($("#trend-chart"),{type:"line",data:{labels:d.history.map(r=>date(r.recorded_at)),datasets:[{label:"AQI",data:d.history.map(r=>r.aqi),borderColor:"#426e50",tension:.3},{label:"Temperature °C",data:d.history.map(r=>r.temp),borderColor:"#c9a66a",tension:.3}]},options:{responsive:true,plugins:{legend:{position:"bottom"}},scales:{y:{beginAtZero:true}}}})}}
async function setupReading(){const f=$("#reading-form");if(!f)return;const locs=await api("/api/locations");$("#reading-location").innerHTML=locs.map(l=>'<option value="'+l.id+'">'+esc(l.name)+'</option>').join("");f.onsubmit=async e=>{e.preventDefault();const d=Object.fromEntries(new FormData(f));["aqi","temp","humidity","ph","turbidity","pm25","pm10"].forEach(k=>d[k]=d[k]===""?null:Number(d[k]));d.location_id=Number(d.location_id);const msg=$("#reading-message");try{await api("/api/readings",{method:"POST",body:JSON.stringify(d)});msg.textContent="Reading saved to SQLite.";f.reset();await dashboard()}catch(err){msg.textContent=err.message}}}
async function analysis(){const d=await api("/api/analysis/"+page);let val="",cat="",detail=[];if(page==="air"){val=fmt(d.value);cat=d.category;detail=["PM2.5: "+fmt(d.pm25," µg/m³"),"PM10: "+fmt(d.pm10," µg/m³"),"Source: "+d.source]}if(page==="heat"){val=fmt(d.heat_index_estimate,"°C");cat=d.category;detail=["Ambient: "+fmt(d.temperature_c,"°C"),"Humidity: "+fmt(d.humidity,"%"),"Source: "+d.source]}if(page==="water"){val="pH "+fmt(d.ph);cat="Indicator snapshot";detail=["Turbidity: "+fmt(d.turbidity_ntu," NTU"),"Source: "+d.source]}if(page==="risk"){val=d.score==null?"Insufficient data":d.score+"/100";cat=d.classification;detail=d.explanations}$("#analysis-value").textContent=val;$("#analysis-category").textContent=cat;$("#analysis-explanation").textContent=d.explanation||d.method;$("#analysis-detail").innerHTML=detail.map(x=>"<span>"+esc(x)+"</span>").join("")}
async function reports(){const data=await api("/api/reports"),box=$("#reports-container");box.innerHTML=data.length?data.map(r=>'<article class="report-item"><div class="report-meta"><span>#'+r.id+" · "+date(r.created_at)+'</span><span class="pill">'+esc(r.status)+'</span></div><h4>'+esc(r.category)+" — "+esc(r.location)+'</h4><p>'+esc(r.description)+'</p><p class="report-status-note">Status: '+esc(r.status)+'</p></article>').join(""):"No reports submitted yet.";}
async function setupReports(){const f=$("#report-form");if(!f)return;await reports();$("#refresh-reports").onclick=reports;f.onsubmit=async e=>{e.preventDefault();const msg=$("#report-message");try{await api("/api/reports",{method:"POST",body:JSON.stringify(Object.fromEntries(new FormData(f)))});msg.textContent="Report submitted.";f.reset();reports()}catch(err){msg.textContent=err.message}}}
async function map(){const m=L.map("eco-map").setView([13.02,80.19],10);L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",{attribution:"© OpenStreetMap"}).addTo(m);const locs=await api("/api/locations"),rs=await api("/api/readings");$("#map-list").innerHTML="";locs.forEach(l=>{const latest=rs.find(r=>r.location_id===l.id);if(l.lat!=null&&l.lon!=null)L.marker([l.lat,l.lon]).addTo(m).bindPopup("<b>"+esc(l.name)+"</b><br>Illustrative demo location");const el=document.createElement("div");el.className="map-item";el.innerHTML="<b>"+esc(l.name)+"</b><span>Illustrative monitoring location</span>AQI "+(latest?fmt(latest.aqi):"—");$("#map-list").append(el)})}

async function heatWarnings(){
 const f=$("#heat-warning-form");if(!f)return;
 const box=$("#heat-warning-results"),msg=$("#heat-warning-message");
 f.onsubmit=async e=>{
  e.preventDefault();msg.textContent="Loading official IMD district warnings…";box.innerHTML="<p>Loading…</p>";
  const district=String(new FormData(f).get("district")||"").trim();
  try{
   const d=await api("/api/india/heat-warnings"+(district?"?district="+encodeURIComponent(district):""));
   $("#heat-warning-count").textContent=d.count+" districts";
   $("#heat-warning-note").textContent=d.source+" · "+d.data_type+" Retrieved "+date(d.retrieved_at)+". "+d.note;
   box.innerHTML=d.records.length?d.records.map(r=>'<article class="panel"><span class="eyebrow">'+esc(r.date||"Issue date unavailable")+'</span><h3>'+esc(r.district||"District")+'</h3><p>'+r.days.map(day=>'<b>Day '+day.day+':</b> '+esc(day.warnings.join(", ")||"No coded warning")).join("<br>")+'</p></article>').join(""):"<p>No matching district warnings were returned by IMD.</p>";
   msg.textContent="Loaded official IMD warning records.";
  }catch(err){$("#heat-warning-count").textContent="Unavailable";box.innerHTML='<article class="panel">'+esc(err.message)+'</article>';msg.textContent=err.message}
 };
}
async function indiaData(){
 const f=$("#india-filter-form");if(!f)return;
 const body=$("#india-readings-body"),msg=$("#india-message");
 f.onsubmit=async e=>{
  e.preventDefault();msg.textContent="Loading official India-wide data…";body.innerHTML='<tr><td colspan="6">Loading…</td></tr>';
  const values=new FormData(f),params=new URLSearchParams();
  const state=String(values.get("state")||"").trim(),city=String(values.get("city")||"").trim();
  if(state)params.set("state",state);if(city)params.set("city",city);
  try{
   const d=await api("/api/india/air-quality?"+params.toString());
   $("#india-count").textContent=d.count+" station-pollutant rows";
   $("#india-source-note").textContent=d.source+" · "+d.data_type+" Retrieved "+date(d.retrieved_at)+". "+d.note;
   body.innerHTML=d.records.length?d.records.map(r=>'<tr><td>'+esc((r.state||"").replace(/_/g," "))+'</td><td>'+esc(r.city||"—")+'</td><td>'+esc(r.station||"—")+'</td><td>'+esc(r.pollutant||"—")+'</td><td>'+esc(r.average||"—")+'</td><td>'+esc(r.last_update||"—")+'</td></tr>').join(""):'<tr><td colspan="6">No matching station readings were returned.</td></tr>';
   msg.textContent="Loaded "+d.count+" rows. Source: CPCB / data.gov.in.";
  }catch(err){$("#india-count").textContent="Unavailable";body.innerHTML='<tr><td colspan="6">'+esc(err.message)+'</td></tr>';msg.textContent=err.message}
 };
}
async function waterExplorer(){
 const f=$("#water-data-form");if(!f)return;
 const head=$("#water-data-head"),body=$("#water-data-body"),msg=$("#water-data-message");
 const prev=$("#water-page-prev"),next=$("#water-page-next"),pageLabel=$("#water-page-label");
 let currentPage=1,totalPages=1;
 async function loadPage(page){
  msg.textContent="Fetching CPCB records from NWDP…";
  body.innerHTML='<tr><td colspan="8">Loading official dataset…</td></tr>';
  const values=new FormData(f),type=String(values.get("type")||"physical"),station=String(values.get("station")||"").trim();
  const params=new URLSearchParams({type,page:String(page)});if(station)params.set("station",station);
  try{
   const d=await api("/api/india/water-quality?"+params.toString());
   currentPage=d.page;totalPages=d.total_pages;
   const fields=(d.fields||[]).slice(0,8);
   $("#water-data-count").textContent=d.total_matching+" records";
   $("#water-data-note").textContent=d.source+" · "+d.data_type+" Retrieved "+date(d.retrieved_at)+". "+d.note;
   head.innerHTML="<tr>"+fields.map(k=>"<th>"+esc(k)+"</th>").join("")+"</tr>";
   body.innerHTML=d.records.length?d.records.map(row=>"<tr>"+fields.map(k=>"<td>"+esc(row[k]||"—")+"</td>").join("")+"</tr>").join(""):"<tr><td colspan='"+Math.max(fields.length,1)+"'>No matching records found.</td></tr>";
   pageLabel.textContent="Page "+currentPage+" of "+totalPages+" · "+d.count+" shown";
   prev.disabled=currentPage<=1;next.disabled=currentPage>=totalPages;
   msg.textContent="Loaded page "+currentPage+" from the Tamil Nadu "+d.parameter_group+" dataset.";
  }catch(err){
   $("#water-data-count").textContent="Unavailable";
   body.innerHTML="<tr><td>"+esc(err.message)+"</td></tr>";
   msg.textContent=err.message;
  }
 }
 f.onsubmit=e=>{e.preventDefault();loadPage(1)};
 prev.onclick=()=>{if(currentPage>1)loadPage(currentPage-1)};
 next.onclick=()=>{if(currentPage<totalPages)loadPage(currentPage+1)};
}
if(page==="india-water")waterExplorer();if(page==="india")indiaData();if(page==="heat")heatWarnings();if(page==="dashboard"){dashboard().catch(e=>$("#data-notice").textContent=e.message);setupReading().catch(e=>$("#reading-message").textContent=e.message)}if(["air","heat","water","risk"].includes(page))analysis().catch(e=>$("#analysis-explanation").textContent=e.message);if(page==="reports")setupReports().catch(e=>$("#reports-container").textContent=e.message);if(page==="map"&&window.L)map().catch(e=>$("#map-list").textContent=e.message)})();