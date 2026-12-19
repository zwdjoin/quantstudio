import argparse,json,logging

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--port',type=int,default=8785)
    args=parser.parse_args()
    if not 1024<=args.port<=65535:parser.error('port must be 1024..65535')
    logging.basicConfig(level=logging.INFO,format='%(message)s')
    logging.getLogger('pfrt').info(json.dumps({'event':'foundation_start','host':'127.0.0.1','port':args.port}))
    import uvicorn
    from .app import create_app
    uvicorn.run(create_app(),host='127.0.0.1',port=args.port,access_log=False,proxy_headers=False)
if __name__=='__main__':main()
