"""Compal HGX Web session protocol from the validated legacy implementation."""
import urllib.request,urllib.parse,urllib.error,http.cookiejar,json,gzip,ssl,time,sys
class WebClient:
    def __init__(self,host,user,password,timeout=30,verbose=False,deadline=None):
        self.deadline=deadline
        self.base='https://'+host
        self.timeout=timeout
        self.verbose=verbose
        self.headers={'Origin':self.base,'Referer':self.base+'/','X-Requested-With':'XMLHttpRequest'}
        self.op=urllib.request.build_opener(urllib.request.HTTPSHandler(context=ssl._create_unverified_context()),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        x=self.request('/api/session',urllib.parse.urlencode({'username':user,'password':password}).encode(),'POST')
        if not x.get('CSRFToken'):raise RuntimeError('No login CSRF token')
        self.headers['X-CSRFTOKEN']=x['CSRFToken']
    def request(self,path,data=None,method=None):
        verb=method or ('POST' if data is not None else 'GET')
        timeout=self.timeout
        if self.deadline is not None:
            timeout=min(timeout,self.deadline-time.monotonic())
            if timeout<=0:raise RuntimeError("Compal web query budget exhausted")
        start=time.monotonic()
        if self.verbose:print(verb+' '+path+' ...',file=sys.stderr,flush=True)
        req=urllib.request.Request(self.base+path,data=data,headers=self.headers,method=method)
        try:
            with self.op.open(req,timeout=timeout) as r:
                raw=r.read()
                if raw[:2]==b'\x1f\x8b':raw=gzip.decompress(raw)
                result=json.loads(raw) if raw else None
        except Exception as e:
            raise RuntimeError('%s %s failed after %.2fs (timeout=%ss): %s'%(verb,path,time.monotonic()-start,self.timeout,e)) from e
        if self.verbose:print('%s %s OK %.2fs %s bytes'%(verb,path,time.monotonic()-start,len(raw)),file=sys.stderr,flush=True)
        return result
    def close(self):
        try:self.request('/api/session',method='DELETE')
        except Exception as e:
            print('Warning: logout failed: '+str(e),file=sys.stderr)
