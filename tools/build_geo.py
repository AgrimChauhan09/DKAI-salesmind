"""Builds backend/content/geo.json.gz from GeoNames (CC BY 4.0, https://www.geonames.org). Needed only to refresh the place data.

Run: python tools/build_geo.py <folder>   The folder must hold these downloads:
  pin.zip     https://download.geonames.org/export/zip/IN.zip          PIN codes and areas (India Post)
  cities.zip  https://download.geonames.org/export/dump/cities500.zip  towns with population
  admin1.txt  https://download.geonames.org/export/dump/admin1CodesASCII.txt
  admin2.txt  https://download.geonames.org/export/dump/admin2Codes.txt"""
import gzip, json, sys, zipfile
from pathlib import Path

RENAME = {'Andaman and Nicobar':'Andaman and Nicobar Islands','Andaman & Nicobar Islands':'Andaman and Nicobar Islands','Jammu & Kashmir':'Jammu and Kashmir','Pondicherry':'Puducherry'}
LADAKH = {'leh','kargil','leh ladakh','ladakh'}   # India Post still lists these under Jammu and Kashmir

def main(folder):
    folder = Path(folder)
    lines = lambda text: [l.split('\t') for l in text.splitlines() if l]
    zipped = lambda name,member: lines(zipfile.ZipFile(folder/name).read(member).decode('utf8'))
    states = {r[0][3:]:RENAME.get(r[1],r[1]) for r in lines((folder/'admin1.txt').read_text(encoding='utf8')) if r[0].startswith('IN.')}
    districts = {tuple(r[0].split('.')[1:]):r[2] for r in lines((folder/'admin2.txt').read_text(encoding='utf8')) if r[0].startswith('IN.')}
    cities = []
    for r in zipped('cities.zip','cities500.txt'):
        if r[8]!='IN' or r[10] not in states: continue
        other = sorted({a for a in r[3].split(',') if a.isascii() and a.replace(' ','').replace('-','').isalpha() and 3<len(a)<30}-{r[1],r[2]})
        cities.append([r[2],other,states[r[10]],districts.get((r[10],r[11]),''),round(float(r[4]),4),round(float(r[5]),4),int(r[14])])
    cities.sort(key=lambda c: (-c[6],c[0]))
    pins, areas = {}, {}
    for r in zipped('pin.zip','IN.txt'):
        state = 'Ladakh' if r[5].lower() in LADAKH else RENAME.get(r[3],r[3])
        pins.setdefault(r[1],[state,r[5],round(float(r[9]),4),round(float(r[10]),4)])
        areas.setdefault(r[1],[]).append(r[2])
    data = dict(source='GeoNames, CC BY 4.0, https://www.geonames.org',districts=sorted([states[a],n] for (a,_),n in districts.items() if a in states),cities=cities,pins=pins,areas=areas)
    out = Path(__file__).resolve().parent.parent/'backend'/'content'/'geo.json.gz'
    out.write_bytes(gzip.compress(json.dumps(data,ensure_ascii=False,separators=(',',':')).encode(),9,mtime=0))
    print(out.name,out.stat().st_size,'bytes;',len(cities),'towns,',len(pins),'PIN codes,',len(data['districts']),'districts,',len({d[0] for d in data['districts']}),'states and UTs')

if __name__=='__main__': main(sys.argv[1])
