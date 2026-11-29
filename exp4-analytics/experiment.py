import argparse,csv,hashlib,json,os,random,time,datetime,platform
from pathlib import Path
from collections import defaultdict
from decimal import Decimal
ROOT=Path(__file__).resolve().parent; OUT=ROOT/'results'; OUT.mkdir(exist_ok=True)
SIZES=[100000,1000000,3000000]; BASE=datetime.date(2024,1,1); PCTS=[1,10,50,100]
Q={'sum':'SELECT SUM(quantity*unit_price) FROM {t}', 'avg':'SELECT AVG(unit_price) FROM {t}', 'group':'SELECT region,SUM(quantity*unit_price) FROM {t} GROUP BY region ORDER BY region', 'point':'SELECT * FROM {t} WHERE sale_id=50000'}
for p in PCTS:
    Q[f'date_{p}']=f"SELECT COUNT(*),SUM(quantity*unit_price) FROM {{t}} WHERE sale_date < '{BASE+datetime.timedelta(days=round(366*p/100))}'"
def generate(n):
    rng=random.Random(4411); path=OUT/f'sales_{n}.csv'; total=prices=0; groups=defaultdict(int); counts=defaultdict(int); filtered=defaultdict(int); point=None
    dates=[str(BASE+datetime.timedelta(days=i)) for i in range(366)]
    with path.open('w',newline='') as f:
        w=csv.writer(f,lineterminator='\n')
        for i in range(1,n+1):
            day=(i-1)*366//n; region=rng.choice(['East','West','North','South','Central']); cat=f'Category{rng.randrange(10)}'; qty=rng.randint(1,10); cents=rng.randint(100,100000); value=qty*cents
            row=[i,dates[day],region,cat,qty,f'{cents//100}.{cents%100:02d}']; w.writerow(row); total+=value; prices+=cents; groups[region]+=value
            for p in PCTS:
                if day<round(366*p/100): counts[p]+=1; filtered[p]+=value
            if i==50000: point=row
    with path.open('rb') as f: sha=hashlib.file_digest(f,'sha256').hexdigest()
    result=dict(rows=n,sha256=sha,bytes=path.stat().st_size,revenue_cents=total,average_price=prices/n/100,region_revenue_cents=dict(groups),date_counts=dict(counts),date_revenue_cents=dict(filtered),point=point)
    (OUT/f'expected_{n}.json').write_text(json.dumps(result,indent=2)); print('Generated',n,sha,flush=True); return result

def run(sizes,repeats):
    import pymysql
    db=pymysql.connect(host=os.getenv('DB_HOST','127.0.0.1'),port=int(os.getenv('DB_PORT','3307')),user=os.getenv('DB_USER','root'),password=os.getenv('DB_PASSWORD',''),autocommit=True,local_infile=True); c=db.cursor()
    c.execute('SELECT VERSION()'); version=c.fetchone()[0]; c.execute('SHOW ENGINES'); engines=c.fetchall(); print(version,engines)
    (OUT/'environment.json').write_text(json.dumps(dict(version=version,engines=engines,client_platform=platform.platform(),client_cpu_count=os.cpu_count()),default=str,indent=2))
    assert all(any(str(r[0]).lower()==e and r[1] in ('YES','DEFAULT') for r in engines) for e in ['innodb','columnstore']), 'Both engines required'
    c.execute('CREATE DATABASE IF NOT EXISTS exp4_benchmark'); c.execute('USE exp4_benchmark'); c.execute('SET SESSION query_cache_type=OFF')
    tables={'InnoDB':'sales_innodb','ColumnStore':'sales_columnstore'}; fields='sale_id BIGINT, sale_date DATE, region VARCHAR(20), category VARCHAR(30), quantity INT, unit_price DECIMAL(10,2)'
    with (OUT/'timings.csv').open('w',newline='') as f,(OUT/'plans.txt').open('w') as plans:
        w=csv.writer(f); w.writerow(['rows','query','engine','repeat','ms'])
        for n in sizes:
            e=generate(n); path=OUT/f'sales_{n}.csv'
            for engine,t in tables.items():
                c.execute(f'DROP TABLE IF EXISTS {t}'); extra=', PRIMARY KEY(sale_id), INDEX idx_date(sale_date)' if engine=='InnoDB' else ''
                c.execute(f'CREATE TABLE {t} ({fields}{extra}) ENGINE={engine}'); c.execute('SELECT ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s',(t,)); assert c.fetchone()[0].lower()==engine.lower()
                c.execute(f"LOAD DATA LOCAL INFILE %s INTO TABLE {t} FIELDS TERMINATED BY ',' LINES TERMINATED BY '\\n'",(str(path),)); c.execute(f'SELECT COUNT(*) FROM {t}'); assert c.fetchone()[0]==n
                if engine=='InnoDB': c.execute(f'ANALYZE TABLE {t}'); c.fetchall()
            def check(q,r):
                if q=='sum': assert Decimal(str(r[0][0]))*100==e['revenue_cents']
                elif q=='avg': assert abs(float(r[0][0])-e['average_price'])<0.0001
                elif q=='group': assert {a:Decimal(str(b))*100 for a,b in r}==e['region_revenue_cents']
                elif q=='point': assert len(r)==1 and list(map(str,r[0]))==list(map(str,e['point']))
                else:
                    p=int(q.split('_')[1]); assert r[0][0]==e['date_counts'][p] and Decimal(str(r[0][1]))*100==e['date_revenue_cents'][p]
            for q,sql in Q.items():
                for engine,t in tables.items():
                    stmt=sql.format(t=t); c.execute(stmt); check(q,c.fetchall())
                    try: c.execute('EXPLAIN '+stmt); plans.write(f'{n} {q} {engine}: {c.fetchall()}\n')
                    except Exception as err: plans.write(f'{n} {q} {engine}: EXPLAIN unavailable: {err}\n')
                for i in range(repeats):
                    order=list(tables); random.Random(n+i).shuffle(order)
                    for engine in order:
                        start=time.perf_counter(); c.execute(sql.format(t=tables[engine])); r=c.fetchall(); ms=(time.perf_counter()-start)*1000; check(q,r); w.writerow([n,q,engine,i+1,ms]); f.flush()
            print('Validated and measured',n,flush=True)
    db.close()
def analyze():
    import pandas as pd
    import matplotlib.pyplot as plt
    d=pd.read_csv(OUT/'timings.csv'); assert len(d)>0 and set(d.engine)=={'InnoDB','ColumnStore'}
    g=d.groupby(['rows','query','engine']).ms.agg(median_ms='median',runs='count',min_ms='min',max_ms='max').reset_index(); g.to_csv(OUT/'summary.csv',index=False)
    p=g.pivot(index=['rows','query'],columns='engine',values='median_ms'); p['innodb_over_columnstore']=p.InnoDB/p.ColumnStore; p.to_csv(OUT/'comparison.csv'); figs=ROOT/'figures'; figs.mkdir(exist_ok=True)
    for n in sorted(d.rows.unique()):
        ax=p.loc[n][['InnoDB','ColumnStore']].plot.bar(logy=True); ax.set_ylabel('Median latency (ms; log scale)'); ax.set_title(f'{n:,} rows'); plt.tight_layout(); plt.savefig(figs/f'queries_{n}.png',dpi=180); plt.close()
    for q in ['sum','group','point']:
        ax=p.xs(q,level='query')[['InnoDB','ColumnStore']].plot(marker='o',logy=True); ax.set_ylabel('Median latency (ms; log scale)'); ax.set_xlabel('Rows'); ax.set_title(q); plt.tight_layout(); plt.savefig(figs/f'scaling_{q}.png',dpi=180); plt.close()
    n=max(d.rows); sub=p.loc[n].loc[[f'date_{x}' for x in PCTS],['InnoDB','ColumnStore']]; sub.index=PCTS; ax=sub.plot(marker='o',logy=True); ax.set_xlabel('Approximate qualifying rows (%)'); ax.set_ylabel('Median latency (ms; log scale)'); plt.tight_layout(); plt.savefig(figs/'selectivity.png',dpi=180); plt.close()
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('mode',choices=['generate','run','analyze']); p.add_argument('--sizes',nargs='+',type=int,default=SIZES); p.add_argument('--repeats',type=int,default=7); a=p.parse_args()
    if a.mode=='generate':
        for n in a.sizes: generate(n)
    elif a.mode=='run': run(a.sizes,a.repeats)
    else: analyze()
