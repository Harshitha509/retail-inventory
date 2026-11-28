import json, statistics, time, urllib.request, csv
from pathlib import Path
URL='http://localhost:8000'
def main():
    measurements={}
    for endpoint in ['/health','/inventory','/analytics/overview','/replenishment/recommendations']:
        samples=[]
        for _ in range(20):
            start=time.perf_counter()
            with urllib.request.urlopen(URL+endpoint) as r:r.read()
            samples.append((time.perf_counter()-start)*1000)
        s=sorted(samples); measurements[endpoint]={'samples':len(s),'mean_ms':round(statistics.mean(s),3),'p50_ms':round(statistics.median(s),3),'p95_ms':round(s[min(len(s)-1,int(len(s)*.95))],3)}
    report={'configuration':{'base_url':URL,'requests_per_endpoint':20},'measurements':measurements}
    out=Path('benchmark-results');out.mkdir(exist_ok=True);(out/'api.json').write_text(json.dumps(report,indent=2));
    with (out/'api.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['endpoint','samples','mean_ms','p50_ms','p95_ms']);[w.writerow([k,*v.values()]) for k,v in measurements.items()]
    print(json.dumps(report,indent=2))
if __name__=='__main__':main()
