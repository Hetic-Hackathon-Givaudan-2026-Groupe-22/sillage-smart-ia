#!/usr/bin/env python3
# Descriptive topic-group bootstrap; REAL validation only, not a held-out TEST.
import argparse,json
from pathlib import Path
import pandas as pd,numpy as np

ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--csv',type=Path,required=True)
ap.add_argument('--out',type=Path,required=True)
ap.add_argument('--reps',type=int,default=2000)
args=ap.parse_args()
if args.out.exists():raise FileExistsError(args.out)
df=pd.read_csv(args.csv,encoding='utf-8-sig')
req={'topic_id','decision','quality_status','label_real_observed_6m'}
assert req<=set(df.columns)
accepted=df.decision.isin(['PERSISTANCE_PROBABLE','ESSOUFFLEMENT_PROBABLE'])
assert not accepted[df.quality_status.ne('ANALYSABLE')].any()
df['eligible']=df.quality_status.eq('ANALYSABLE')
df['accepted']=accepted
df['correct']=accepted & (df.decision.eq('PERSISTANCE_PROBABLE').astype(int).eq(df.label_real_observed_6m))
grouped=df.groupby('topic_id')[['eligible','accepted','correct']].sum()
assert len(grouped)==30
arr=grouped.to_numpy(float)
rng=np.random.default_rng(42)
indices=rng.integers(0,len(grouped),(args.reps,len(grouped)))
s=arr[indices].sum(axis=1)
coverage=s[:,1]/np.maximum(s[:,0],1)
accuracy=s[:,2]/np.maximum(s[:,1],1)
report={'status':'GROUP_BOOTSTRAP_DESCRIPTIVE_VALIDATION_NOT_INDEPENDENT',
        'n_topics':30,'n_reps':args.reps,
        'accepted_accuracy_CI95_by_topic':[float(x) for x in np.quantile(accuracy,[.025,.975])],
        'coverage_of_eligible_CI95_by_topic':[float(x) for x in np.quantile(coverage,[.025,.975])],
        'limits':['Resampling reflects 30 development validation topics, not a new independent test',
                  'Model and thresholds reviewed on the same validation, so these intervals can be optimistic']}
args.out.parent.mkdir(parents=True,exist_ok=True)
args.out.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
