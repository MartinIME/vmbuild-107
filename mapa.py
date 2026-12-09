"""Mapa con relieve (Leaflet + Esri World Topo / OpenTopoMap) y camiones animados por las rutas de la última milla."""
import json

# trazados aproximados (lat, lon)
RUTA_PRINCIPAL = {  # planta YPF-AESA Añelo -> pad
    "S1": [(-38.360, -68.770), (-38.355, -68.786), (-38.349, -68.800)],
    "S2": [(-38.349, -68.800), (-38.338, -68.840), (-38.326, -68.872)],
    "S3": [(-38.326, -68.872), (-38.290, -68.890), (-38.250, -68.905), (-38.214, -68.918)],
    "S4": [(-38.214, -68.918), (-38.205, -68.960), (-38.190, -69.010), (-38.178, -69.050)],
}
RUTA_ALLEN = [(-38.977, -67.827), (-38.955, -67.900), (-38.934, -67.990), (-38.880, -68.060), (-38.829, -68.131),
              (-38.700, -68.250), (-38.560, -68.450), (-38.450, -68.640), (-38.360, -68.770)]
PICADA = [(-38.349, -68.800), (-38.300, -68.830), (-38.250, -68.860), (-38.214, -68.918)]
PUNTOS = [(-38.360, -68.770, "Planta de arenas YPF-AESA · Añelo", "planta"), (-38.178, -69.050, "Pad VM-Norte (sand pile)", "pad"),
          (-38.977, -67.827, "Planta Allen · contingencia", "planta2"), (-38.326, -68.872, "Rotonda RP 7 / RP 17", "nodo"),
          (-38.214, -68.918, "Desvío a yacimiento", "nodo")]


def html_mapa(riesgos, alto=600):
    """riesgos: lista de dicts {tramo, prob, texto, tipo}. Tramos: S1..S4, ALL (paro)."""
    seg_prob = {}
    for r in riesgos:
        if r["tramo"] in RUTA_PRINCIPAL:
            seg_prob[r["tramo"]] = max(seg_prob.get(r["tramo"], 0), r["prob"])
    segs = [{"id": k, "pts": v, "p": seg_prob.get(k, 0)} for k, v in RUTA_PRINCIPAL.items()]
    marcas = []
    for r in riesgos:
        if r["tramo"] in RUTA_PRINCIPAL:
            pts = RUTA_PRINCIPAL[r["tramo"]]
            lat, lon = pts[len(pts) // 2]
        else:
            lat, lon = -38.70, -68.25          # paro: sobre la ruta de acceso regional
        marcas.append({"lat": lat, "lon": lon, "p": r["prob"], "t": r["texto"], "tipo": r["tipo"]})
    data = json.dumps({"segs": segs, "allen": RUTA_ALLEN, "picada": PICADA, "puntos": PUNTOS, "marcas": marcas})
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.css"/>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<style>
html,body{{margin:0;height:100%;background:#0a0f1a;font-family:Inter,system-ui,sans-serif}}
#m{{height:{alto}px;border-radius:12px;overflow:hidden}}
.truck{{font-size:24px;filter:drop-shadow(0 2px 3px rgba(0,0,0,.6));transition:none}}
.pulse{{width:18px;height:18px;border-radius:50%;background:rgba(239,68,68,.85);box-shadow:0 0 0 0 rgba(239,68,68,.7);animation:p 1.6s infinite}}
.pulse.y{{background:rgba(245,158,11,.9);box-shadow:0 0 0 0 rgba(245,158,11,.7)}}
@keyframes p{{70%{{box-shadow:0 0 0 18px rgba(239,68,68,0)}}100%{{box-shadow:0 0 0 0 rgba(239,68,68,0)}}}}
.lbl{{background:rgba(10,15,26,.85);color:#e6edf7;border:1px solid #1f2a3d;border-radius:6px;padding:2px 6px;font-size:11px;font-weight:600;white-space:nowrap}}
.leaflet-container{{background:#0f172a}}
@media (prefers-reduced-motion:reduce){{.pulse{{animation:none}}}}
</style></head><body><div id="m"></div><script>
const D={data};
function cargar(srcs){{
  if(!srcs.length){{document.getElementById('m').innerHTML='<div style="color:#8b9bb4;padding:20px">No se pudo cargar el mapa (sin acceso a la librería).</div>';return;}}
  const s=document.createElement('script');s.src=srcs[0];s.onload=iniciar;s.onerror=()=>cargar(srcs.slice(1));document.head.appendChild(s);
}}
cargar(['https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.9.4/leaflet.min.js','https://unpkg.com/leaflet@1.9.4/dist/leaflet.js']);
function iniciar(){{
try {{
const map=L.map('m',{{zoomControl:false,attributionControl:true}});
L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Topo_Map/MapServer/tile/{{z}}/{{y}}/{{x}}',
  {{maxZoom:16,attribution:'Relieve: Esri World Topo'}}).addTo(map);
const col=p=>p>=0.3?'#ef4444':p>=0.15?'#f59e0b':'#22c55e';
let main=[];
D.segs.forEach(s=>{{L.polyline(s.pts,{{color:'#0a0f1a',weight:9,opacity:.6}}).addTo(map);
  L.polyline(s.pts,{{color:col(s.p),weight:5}}).addTo(map); main=main.concat(main.length?s.pts.slice(1):s.pts);}});
L.polyline(D.picada,{{color:'#94a3b8',weight:3,dashArray:'6 6'}}).addTo(map).bindTooltip('Picada alternativa (ripio)');
L.polyline(D.allen,{{color:'#38bdf8',weight:4,dashArray:'8 6',opacity:.9}}).addTo(map).bindTooltip('Ruta de contingencia desde Allen (RN 22 · RP 7)');
D.puntos.forEach(([la,lo,n,t])=>{{
  const big=t!=='nodo';
  L.circleMarker([la,lo],{{radius:big?8:5,color:'#e6edf7',weight:2,fillColor:big?'#38bdf8':'#0a0f1a',fillOpacity:1}}).addTo(map);
  if(big) L.marker([la,lo],{{icon:L.divIcon({{className:'',html:'<div class="lbl">'+n+'</div>',iconAnchor:[-10,10]}})}}).addTo(map);
}});
D.marcas.forEach(m=>{{
  L.marker([m.lat,m.lon],{{icon:L.divIcon({{className:'',html:'<div class="pulse '+(m.p<0.2?'y':'')+'"></div>',iconSize:[18,18],iconAnchor:[9,9]}})}})
   .addTo(map).bindTooltip(m.t+' · prob. '+Math.round(m.p*100)+'%');
}});
map.fitBounds(L.latLngBounds(main.concat(D.allen)).pad(0.08));
function anim(path,secs,offset){{
  const d=[0];for(let i=1;i<path.length;i++)d.push(d[i-1]+map.distance(path[i-1],path[i]));
  const tot=d[d.length-1];
  const mk=L.marker(path[0],{{icon:L.divIcon({{className:'truck',html:'🚚',iconSize:[26,26],iconAnchor:[13,13]}})}}).addTo(map);
  const t0=performance.now()-offset*1000;
  function step(t){{
    const f=((t-t0)/1000%secs)/secs, x=f*tot;
    let i=1;while(i<d.length-1&&d[i]<x)i++;
    const r=(x-d[i-1])/(d[i]-d[i-1]||1);
    mk.setLatLng([path[i-1][0]+(path[i][0]-path[i-1][0])*r,path[i-1][1]+(path[i][1]-path[i-1][1])*r]);
    requestAnimationFrame(step);
  }}
  if(!matchMedia('(prefers-reduced-motion: reduce)').matches) requestAnimationFrame(step);
}}
anim(main,14,0);anim(main,14,7);anim(D.allen,22,3);
}} catch(e) {{ document.getElementById('m').innerHTML='<div style="color:#8b9bb4;padding:20px">No se pudo cargar el mapa: '+e.message+'</div>'; }}
}}
</script></body></html>"""
