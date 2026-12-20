"""Monotonic sequence alignment with squared frequency residuals and optional skips."""
import json,pickle
from pathlib import Path
import numpy as np
from numba import njit
@njit(cache=True)
def align(g,f,s,sigma,penalty):
 n=len(g);m=len(f);d=np.zeros((n+1,m+1));a=np.zeros((n+1,m+1),np.int8)
 for i in range(1,n+1):d[i,0]=i*penalty;a[i,0]=1
 for j in range(1,m+1):d[0,j]=j*penalty;a[0,j]=2
 for i in range(1,n+1):
  for j in range(1,m+1):
   vals=(d[i-1,j-1]+((f[j-1]-s*g[i-1])/sigma)**2,d[i-1,j]+penalty,d[i,j-1]+penalty)
   k=0
   if vals[1]<vals[k]:k=1
   if vals[2]<vals[k]:k=2
   d[i,j]=vals[k];a[i,j]=k
 mapping=np.full(m,-1,np.int64);i=n;j=m
 while i or j:
  k=a[i,j]
  if k==0:mapping[j-1]=i-1;i-=1;j-=1
  elif k==1:i-=1
  else:j-=1
 return d[n,m],mapping
