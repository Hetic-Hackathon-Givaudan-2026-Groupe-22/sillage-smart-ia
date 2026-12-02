"""CLI creation des vrais embeddings : py -3.12 -m agent3_m5.build_vectors."""
from pathlib import Path
import argparse,json
from .vector_store import build_vector_index

def main():
    a=argparse.ArgumentParser()
    a.add_argument('--index',type=Path,default=Path('agent3_m5/data/index.jsonl'))
    a.add_argument('--batch-size',type=int,default=20)
    args=a.parse_args()
    if not 1<=args.batch_size<=100:raise ValueError('batch-size must be between 1 and 100')
    print(json.dumps(build_vector_index(args.index,args.batch_size),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
