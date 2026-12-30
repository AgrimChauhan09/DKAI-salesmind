"""Small Milvus / Zilliz Cloud client over its REST API. Standard library only."""
import http.client, json, os, queue
from urllib.parse import urlsplit
from . import config

class Down(Exception):
    """Milvus could not be reached or refused the request."""

idle = queue.LifoQueue(8)   # open connections, so a request does not repeat the TLS handshake

def connect():
    uri = urlsplit(os.getenv('MILVUS_URI',''))
    if not uri.hostname or not os.getenv('MILVUS_TOKEN'): raise Down('Add MILVUS_URI and MILVUS_TOKEN to .env.')
    kind = http.client.HTTPSConnection if uri.scheme=='https' else http.client.HTTPConnection
    return kind(uri.hostname,uri.port,timeout=20)

def post(path,**body):
    """Every call in this app gives the same result if repeated, so a dropped connection is retried once."""
    raw = json.dumps(body).encode()
    head = {'Authorization':'Bearer '+os.getenv('MILVUS_TOKEN',''),'Content-Type':'application/json','Accept':'application/json'}
    for last in (False,True):
        try: con = connect() if last else idle.get_nowait()
        except queue.Empty: con = connect()
        try:
            con.request('POST','/v2/vectordb/'+path,raw,head)
            reply = con.getresponse(); status, text = reply.status, reply.read()
        except (http.client.HTTPException,OSError) as e:
            con.close()
            if last: raise Down('No connection to Milvus: '+type(e).__name__) from None
            continue
        try: idle.put_nowait(con)
        except queue.Full: con.close()
        try: data = json.loads(text)
        except ValueError: data = {}
        if status!=200 or data.get('code')!=0: raise Down(f"Milvus {path}: {status} {data.get('code')} {str(data.get('message'))[:200]}")
        return data.get('data')

def create(name,fields):
    """Create a collection if it is missing. Milvus needs a vector in each one, so it gets a small unused one."""
    if post('collections/has',collectionName=name)['has']: return False
    columns = [dict(fieldName=f,dataType='VarChar' if size else 'Int64',**(dict(elementTypeParams=dict(max_length=size)) if size else {}),**(dict(isPrimary=True) if f=='id' else {})) for f,size in fields.items()]
    columns.append(dict(fieldName='vector',dataType='FloatVector',elementTypeParams=dict(dim=2)))
    post('collections/create',collectionName=name,schema=dict(autoId=False,enableDynamicField=False,fields=columns),
         indexParams=[dict(fieldName='vector',indexName='vector',metricType='L2',params=dict(index_type='AUTOINDEX'))],params=dict(consistencyLevel='Strong'))
    return True

def put(name,rows): post('entities/upsert',collectionName=name,data=[dict(r,vector=[0.0,0.0]) for r in rows])
def query(name,where,fields,limit=1000,offset=0):
    return post('entities/query',collectionName=name,filter=where,outputFields=fields,limit=limit,offset=offset,consistencyLevel='Strong') or []
def delete(name,where): post('entities/delete',collectionName=name,filter=where)
