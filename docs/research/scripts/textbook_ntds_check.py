import sys, numpy as np
from scipy.optimize import brentq
sys.stdout.reconfigure(encoding='utf-8')
x_tab = np.array([9,12,11,4,7,2,5,8,5,7,1,6,1,9,4,1,3,3,6,1,11,33,7,91,2,1,87,7,12,9,135,258,16,35],float)
x_lit = x_tab.copy(); x_lit[27]=47
t52 = np.array([9,21,32,36,43,45,50,58,63,70,71,77,78,87,91,92,95,98,104,105,116,149,156,247,249,250,337,384,396,405,540,798,814,849],float)
print("cumsum(lit)==表5.2:", np.array_equal(np.cumsum(x_lit),t52), " cumsum(表5.1)==表5.2:", np.array_equal(np.cumsum(x_tab),t52))

def jm(x):
    n=len(x); i=np.arange(1,n+1)
    def g(N):
        return np.sum(1/(N-(i-1))) - n*np.sum(x)/(N*np.sum(x)-np.sum((i-1)*x))
    N=brentq(g, n-1+1e-9+0.0001, 1e4)
    phi=n/(N*np.sum(x)-np.sum((i-1)*x))
    return N,phi
for n in (26,27,28,31,34):
    try: N,phi=jm(x_lit[:n]); print(f"JM n={n}: N0={N:.4f} phi={phi:.5f}")
    except Exception as e: print("JM",n,e)

def go_time(s):
    N=len(s); sN=s[-1]
    f=lambda b: N/b - np.sum(s) - N*sN*np.exp(-b*sN)/(1-np.exp(-b*sN))
    b=brentq(f,1e-8,1); a=N/(1-np.exp(-b*sN)); return a,b
for n in (26,27,28):
    a,b=go_time(t52[:n]); print(f"GO 时间域 前{n}个: a={a:.4f} b={b:.5f}")
s_alt=np.cumsum(x_tab)
a,b=go_time(s_alt[:28]); print(f"GO 用表5.1累加(第28个=344): a={a:.4f} b={b:.5f}")

# MO (5.24)(5.25)
def mo(t):
    n=len(t); tn=t[-1]
    f=lambda B: n/B - np.sum(t/(B*t+1)) - n*tn/((B*tn+1)*np.log(B*tn+1))
    B=brentq(f,1e-8,10); th=np.log(B*tn+1)/n; return B/th, th
for n in (26,28):
    l0,th=mo(t52[:n]); print(f"MO 前{n}个: lambda0={l0:.5f} theta={th:.5f}")

print("\n--- 表6.4 反推 ---")
tab = {"GM7":[67.5691,61.1801,63.0292,14.2001,20.6027,1.3388],
       "GM9":[67.1329,69.6244,63.0309,28.7061,10.6997,1.7880],
       "JM":[28.44,34.87,45.05,63.63,108.29,2.4388],
       "GO":[29.32,31.62,34.10,36.78,39.68,1.4796],
       "MO":[22.81,37.96,49.98,53.62,56.52,2.2632]}
for act_name, act in (("文献47",x_lit[26:31]),("表5.1=7",x_tab[26:31])):
    print(act_name, act)
    for k,v in tab.items():
        p=np.array(v[:5]); r=np.abs(act-p)/act
        print(f"  {k}: 书AE={v[5]}  mean|rel|={r.mean():.4f}  sum|rel|={r.sum():.4f} MAE={np.abs(act-p).mean():.3f} RMSE={np.sqrt(((act-p)**2).mean()):.3f}")
N,phi=jm(x_lit[:31]); i=np.arange(27,32)
print("JM(n=31) 1/(phi(N-i+1)):", np.round(1/(phi*(N-i+1)),2))
N,phi=jm(x_lit[:26]); print("JM(n=26) 1/(phi(N-i+1)):", np.round(1/(phi*(N-i+1)),2))

print("\n--- AE 变体 ---")
act=x_lit[26:31]
for k,v in tab.items():
    p=np.array(v[:5])
    print(k, v[5], "分母取预测:", round(np.mean(np.abs(act-p)/p),4),
          " 前4个:", round(np.mean(np.abs(act[:4]-p[:4])/act[:4]),4),
          " 后4个:", round(np.mean(np.abs(act[1:]-p[1:])/act[1:]),4),
          " MSPE式6.3:", round(np.sqrt(np.sum(((act-p)/act)**2))/5,4))

print("\n--- GO / MO 预测口径反推 ---")
def cands(m, minv, lam, tprev, i):
    # i: 失效序号 27..31；tprev: 第 i-1 次失效时刻（实测）
    c={}
    c["1/λ(t_{i-1})"]=1/lam(tprev)
    c["m⁻¹(i)-m⁻¹(i-1)"]=minv(i)-minv(i-1)
    c["m⁻¹(i)-t_{i-1}实测"]=minv(i)-tprev
    return c
for n in (26,31):
    a,b=go_time(t52[:n])
    m=lambda t:a*(1-np.exp(-b*t)); minv=lambda k:-np.log(1-k/a)/b if k<a else np.nan; lam=lambda t:a*b*np.exp(-b*t)
    out={}
    for i in range(27,32):
        for k,v in cands(m,minv,lam,t52[i-2],i).items(): out.setdefault(k,[]).append(v)
    print(f"GO n={n} a={a:.3f} b={b:.5f}"); [print("  ",k,np.round(v,2)) for k,v in out.items()]
    l0,th=mo(t52[:n])
    minv=lambda k:(np.exp(th*k)-1)/(l0*th); lam=lambda t:l0/(l0*th*t+1)
    out={}
    for i in range(27,32):
        for k,v in cands(None,minv,lam,t52[i-2],i).items(): out.setdefault(k,[]).append(v)
    print(f"MO n={n}"); [print("  ",k,np.round(v,2)) for k,v in out.items()]
print("书 GO:", tab["GO"][:5], " 书 MO:", tab["MO"][:5])

print("\n--- 书中 GO 列是否为 MO 的 m⁻¹ 差分 ---")
for label,tt in (("表5.2时刻",t52),("表5.1累加(28=7)",np.cumsum(x_tab))):
    for n in range(26,35):
        l0,th=mo(tt[:n]); minv=lambda k:(np.exp(th*k)-1)/(l0*th)
        print(label,n, np.round([minv(i)-minv(i-1) for i in range(27,32)],2), f"theta={th:.4f}")
