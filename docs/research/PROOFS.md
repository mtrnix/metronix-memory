# Proofs for the scale-free abstention test

Companion to [`PROPOSAL.md`](PROPOSAL.md), Section 5. This file gives complete proofs of
Propositions 1–4, the block extension, and an exact account of when Proposition 2
stops holding for mixtures. Numerical checks of Propositions 1–4 and of the mixture
analysis are in `research/abstention/results/step1/` (Step 1 of the proposal;
`SUMMARY.md` there). The Bonferroni combination over several block sizes (Section 7)
rests on the union bound alone and was not simulated.

Where this file and the proposal differ, this file is the corrected version. The main
differences, and the corrections made after an adversarial review of the first draft of
this file, are listed in Section 9.

## 0. Setting and notation

- $X_1,\dots,X_N$ are the scores of the $N$ memory items for one query. Under the null
  hypothesis they are **independent with a common continuous distribution function $F$**
  (assumption A1). Everything below is conditional on the query, so $F$ may differ from
  query to query.
- $X_{(1)}>X_{(2)}>\dots>X_{(N)}$ are the order statistics in decreasing order. With $F$
  continuous, ties have probability zero, so the inequalities are strict almost surely.
- Integers $k\ge 2$ and $1\le j\le k-1$, with $N\ge k+1$.
- Normalised spacings $D_i=i\,(X_{(i)}-X_{(i+1)})$ for $i=1,\dots,k$.
- Block statistic
  $$T_j=\frac{\frac1j\sum_{i=1}^{j}D_i}{\frac1{k-j}\sum_{i=j+1}^{k}D_i},\qquad R_k=T_1 .$$
  The denominator is positive almost surely.
- $S_{j,k}(t)=\Pr\big(F(2j,2(k-j))\ge t\big)$, the survival function of Snedecor's $F$
  distribution with $(2j,2(k-j))$ degrees of freedom. For $j=1$ and $t\ge0$,
  $$S_{1,k}(t)=\Big(1+\frac{t}{k-1}\Big)^{-(k-1)} .$$
- The p-value is $p=S_{j,k}(T_j)$; the test rejects ("something related is stored") when
  $p\le\alpha$.
- $\bar F=1-F$ is the survival function. $H=-\log\bar F$ is the **cumulative hazard**,
  taking values in $[0,\infty]$. $x^*=\sup\{x:F(x)<1\}\le\infty$ is the right endpoint.
- $E_{(1)}>\dots>E_{(N)}$ always denote decreasing order statistics of $N$ independent
  $\mathrm{Exp}(1)$ variables, with $E_{(N+1)}:=0$, and
  $W_i=i\,(E_{(i)}-E_{(i+1)})$.

### 0.1 The tail conditions, stated formally

Let $u<x^*$, where $u=-\infty$ is allowed: then $[u,x^*)$ means $(-\infty,x^*)$ and
$H(u):=0$.

- **Exponential tail above $u$ (A2).** $H$ is affine and strictly increasing on
  $[u,x^*)$: $H(x)=H(u)+(x-u)/\sigma$ for some $\sigma>0$. Then $x^*=\infty$.
- **Log-concave tail above $u$ (A2′).** $H$ is convex on $[u,x^*)$. Equivalent forms:
  - $\bar F$ is log-concave on $[u,x^*)$;
  - if $F$ has a density $f$, the hazard rate $h=f/\bar F$ is non-decreasing almost
    everywhere on $(u,x^*)$ (an *increasing failure rate*, IFR, tail).

  A2 is the boundary case of A2′.
- **Decreasing-hazard tail above $u$.** $H$ is concave on $[u,x^*)$ (a DFR tail).

**Which distributions satisfy A2′ on their whole support.** If $f$ is log-concave, then
$\bar F(x)=\int \mathbf 1\{y\ge x\}f(y)\,dy$ is log-concave, by Prékopa's theorem
applied to the jointly log-concave function $(x,y)\mapsto \mathbf 1\{y\ge x\}f(y)$.
Hence every distribution with a log-concave density satisfies A2′ with $u=-\infty$:

| Distribution | A2′ on the whole support |
|---|---|
| Normal, logistic, Gumbel (max), uniform | yes |
| Weibull with shape $c\ge 1$ | yes (hazard $\propto x^{c-1}$) |
| Gamma with shape $\ge 1$ | yes |
| Beta with both parameters $\ge 1$ | yes |
| Cosine between a fixed vector and a uniform direction in $\mathbb R^d$, $d\ge 3$ | yes; density $\propto (1-t^2)^{(d-3)/2}$ |

Distributions with decreasing-hazard tails, where the test over-fires conditionally on
the top $k+1$ scores lying in the decreasing-hazard region (Section 4.1): Pareto,
Weibull with shape $c<1$, scale mixtures of exponentials (common origin) on the whole
support; Student-$t$ and log-normal only in the far tail, because their hazard first
rises. At small $N$ the Student-$t$ test is conservative (Step 1).

## 1. Two lemmas

**Lemma 1 (hazard transform).** If $F$ is continuous, then $E_i:=H(X_i)$ are independent
$\mathrm{Exp}(1)$ variables. Let $\varphi(e)=\inf\{x:H(x)\ge e\}$ for $e>0$. Then
$X_i=\varphi(E_i)$ almost surely, and $X_{(i)}=\varphi(E_{(i)})$ for every $i$ almost
surely.

*Proof.* $F$ continuous implies $\bar F(X_i)\sim U(0,1)$, so $-\log\bar F(X_i)\sim\mathrm{Exp}(1)$.

$H$ is continuous and non-decreasing. Its flat stretches are intervals on which $F$ puts
no mass, so almost surely no $X_i$ lies in a flat stretch other than at its left
endpoint. On that event $\varphi(H(X_i))=X_i$.

$\varphi$ is non-decreasing, and ties among the $E_i$ have probability zero. So the
decreasing order of the $E_i$ is the decreasing order of the $X_i$. $\square$

**Lemma 2 (Rényi).** $W_1,\dots,W_N$ are independent $\mathrm{Exp}(1)$. Consequently
$(W_1,\dots,W_k)$ is independent of $E_{(k+1)}=\sum_{i=k+1}^{N}W_i/i$.

*Proof.* The decreasing order statistics have density $N!\,e^{-\sum_i e_i}$ on
$\{e_1>\dots>e_N>0\}$.

The map $e\mapsto w$ with $w_i=i(e_i-e_{i+1})$ (and $e_{N+1}=0$) is linear and
triangular, with Jacobian determinant $N!$. It maps the region onto $(0,\infty)^N$.

Also $\sum_i e_i=\sum_i\sum_{m\ge i}(e_m-e_{m+1})=\sum_m m(e_m-e_{m+1})=\sum_m w_m$.

So $w$ has density $N!\,e^{-\sum w_m}/N!=\prod_m e^{-w_m}$. The identity
$E_{(k+1)}=\sum_{i\ge k+1}(E_{(i)}-E_{(i+1)})$ gives the second claim. $\square$

## 2. Proposition 1 (exact null under an exponential tail)

**Statement.** Assume A1, and A2 above $u$. Let $A_u=\{X_{(k+1)}\ge u\}$ with
$\Pr(A_u)>0$. Then, conditionally on $A_u$,
$$T_j\sim F\big(2j,\;2(k-j)\big),$$
for every $N\ge k+1$, every $\sigma>0$ and every location. In particular
$\Pr(p\le\alpha\mid A_u)=\alpha$ for every $\alpha\in(0,1)$. If the tail is exponential
on the whole support, then $A_u$ is the whole sample space and the statements hold
unconditionally.

*Proof.* On $A_u$ all of $X_{(1)},\dots,X_{(k+1)}$ lie in $[u,\infty)$, where
$H$ is affine with slope $1/\sigma$. By Lemma 1, $X_{(i)}-X_{(i+1)}=\sigma(E_{(i)}-E_{(i+1)})$
for $i\le k$, so $D_i=\sigma W_i$ and
$$T_j=\frac{\frac1j\sum_{i\le j}W_i}{\frac1{k-j}\sum_{i=j+1}^{k}W_i}.$$
The scale $\sigma$ cancels.

Up to a null set (Lemma 1), $A_u=\{E_{(k+1)}\ge H(u)\}$, which is determined by
$E_{(k+1)}$. By Lemma 2,
$(W_1,\dots,W_k)$ is independent of $E_{(k+1)}$, so given $A_u$ the $W_i$ are still
independent $\mathrm{Exp}(1)$.

Then $2\sum_{i\le j}W_i\sim\chi^2_{2j}$ and $2\sum_{i>j}W_i\sim\chi^2_{2(k-j)}$, and
they are independent. Their ratio, each divided by its degrees of freedom, is
$F(2j,2(k-j))$.

For $j=1$ there is a direct derivation. With $G=\sum_{i=2}^kW_i\sim\mathrm{Gamma}(k-1,1)$
independent of $W_1$,
$$\Pr(T_1\ge t)=\Pr\big(W_1\ge tG/(k-1)\big)=\mathbb E\big[e^{-tG/(k-1)}\big]=(1+t/(k-1))^{-(k-1)},$$
by the Gamma moment-generating function.

$S_{j,k}$ is continuous and strictly decreasing, so $p=S_{j,k}(T_j)$ is uniform on
$(0,1)$ given $A_u$. $\square$

## 3. Proposition 2 (validity under a log-concave tail)

**Statement.** Assume A1, and A2′ above $u$ (that is, $H$ convex on $[u,x^*)$). Let
$A_u=\{X_{(k+1)}\ge u\}$ with $\Pr(A_u)>0$.

1. *(Pathwise domination.)* Almost surely on $A_u$, $T_j\le T_j^{E}$, where $T_j^{E}$ is
   the same statistic computed from the hazard-transformed scores $E_i=H(X_i)$.
2. *(Valid at every finite size, conditionally.)* For every $N\ge k+1$, $k\ge2$,
   $1\le j\le k-1$ and $t\ge0$,
   $$\Pr(T_j\ge t\mid A_u)\le S_{j,k}(t),\qquad\text{so}\qquad\Pr(p\le\alpha\mid A_u)\le\alpha .$$
3. *(Unconditional.)* For every $N\ge k+1$,
   $$\Pr(p\le\alpha)\le\alpha\Pr(A_u)+\Pr(A_u^c)=\alpha+(1-\alpha)\,\Pr\big(\mathrm{Bin}(N,\bar F(u))\le k\big).$$
   The second term goes to zero exponentially fast as $N\to\infty$, with $k$ and $u$
   fixed.
4. *(Whole-support case.)* If $H$ is convex on $(-\infty,x^*)$ (equivalently: $F$ has an
   interval support and $H$ is convex on it), take $u=-\infty$ (Section 0.1). Then $A_u$
   is the whole sample space and $\Pr(p\le\alpha)\le\alpha$ **for every finite
   $N\ge k+1$ and every $k\ge2$**. No asymptotics are involved. A disconnected support
   does not qualify even if the density is log-concave on each piece: $H$ is then flat
   across the gap and the test can fire at any rate (Section 4).
5. *(Sharpness.)* The bound in part 2 is attained by the exponential tail
   (Proposition 1), so no better bound holds uniformly over A2′.

*Proof.* Work on the almost-sure event of Lemma 1, intersected with $A_u$.

**Step 1: the transform is concave on the relevant range.** $H$ is convex and
non-decreasing on $[u,x^*)$, and $H(x)\to\infty$ as $x\uparrow x^*$ because $F$ is
continuous (in particular, has no atom at a finite $x^*$). Let
$a=\sup\{x\ge u:H(x)=H(u)\}$. A convex non-decreasing function cannot be flat above a
point where it has already increased, so $H$ is continuous and strictly increasing on
$[a,x^*)$. Hence on the open interval $I=(H(u),\infty)$ the inverse
$\varphi=(H|_{(a,x^*)})^{-1}$ is well defined, agrees with the generalised inverse of
Lemma 1, and is strictly increasing and **concave**, being the inverse of a convex
increasing function.

**Step 2: the relevant transformed scores lie in $I$.** On $A_u$ we have
$E_{(k+1)}=H(X_{(k+1)})\ge H(u)$. Equality would need $X_{(k+1)}$ to sit in a flat
stretch of $H$ starting at $u$, which has probability zero. So almost surely
$E_{(1)},\dots,E_{(k+1)}\in I$, and $X_{(i)}=\varphi(E_{(i)})$.

**Step 3: one-sided derivative bounds.** For $\varphi$ concave on the open interval $I$,
the one-sided derivatives $\varphi'_\pm$ exist and are finite. For $x<y$ in $I$,
$$\varphi'_-(x)\ \ge\ \varphi'_+(x)\ \ge\ \frac{\varphi(y)-\varphi(x)}{y-x}\ \ge\ \varphi'_-(y)\ \ge\ \varphi'_+(y),$$
and both one-sided derivatives are non-increasing. Put $c=\varphi'_+(E_{(j+1)})\ge0$.

- *Numerator terms,* $i\le j$. Here $E_{(i+1)}\ge E_{(j+1)}$, so
  $$X_{(i)}-X_{(i+1)}=\varphi(E_{(i)})-\varphi(E_{(i+1)})\le\varphi'_+(E_{(i+1)})\,(E_{(i)}-E_{(i+1)})\le c\,(E_{(i)}-E_{(i+1)}).$$
- *Denominator terms,* $j+1\le i\le k$. Here $E_{(i)}\le E_{(j+1)}$, so
  $$X_{(i)}-X_{(i+1)}\ge\varphi'_-(E_{(i)})\,(E_{(i)}-E_{(i+1)})\ge c\,(E_{(i)}-E_{(i+1)}).$$
  For $i=j+1$ the last step is $\varphi'_-\ge\varphi'_+$ at the same point. For $i>j+1$
  it is the monotonicity chain above.

So $D_i\le cW_i$ for $i\le j$, and $D_i\ge cW_i$ for $i>j$.

**Step 4: $c>0$.** If $c=0$, concavity forces $\varphi$ to be constant on
$[E_{(j+1)},\infty)$. That would mean $X$ takes a single value with positive probability,
contradicting continuity of $F$. Dividing the two sets of inequalities gives
$T_j\le T_j^{E}$, which is part 1.

**Step 5: the probability bound.** $T_j^{E}$ is a function of $(W_1,\dots,W_k)$.
$A_u=\{E_{(k+1)}\ge H(u)\}$ is a function of $E_{(k+1)}$. These are independent by
Lemma 2. Therefore
$$\Pr(T_j\ge t,\,A_u)\le\Pr(T_j^{E}\ge t,\,A_u)=\Pr(T_j^{E}\ge t)\,\Pr(A_u)=S_{j,k}(t)\,\Pr(A_u),$$
using Proposition 1 with $\sigma=1$ for the distribution of $T_j^{E}$. That is part 2.

**Step 6: parts 3 and 4.** Part 3 follows from
$\Pr(p\le\alpha)=\Pr(p\le\alpha,A_u)+\Pr(p\le\alpha,A_u^c)\le\alpha\Pr(A_u)+\Pr(A_u^c)$.
The event $A_u^c$ says that fewer than $k+1$ of the $N$ scores exceed $u$, and that
count is $\mathrm{Bin}(N,\bar F(u))$. Its lower tail decays exponentially by Chernoff's
bound. Part 4 is part 3 with $\Pr(A_u)=1$. $\square$

**Remarks.**

- *What the proof uses.* Part 1 uses only concavity of $\varphi$ on the realised range
  $[E_{(k+1)},E_{(1)}]$, that is, convexity of $H$ between the $(k+1)$-th and the first
  score. Parts 2–4 also use the form of the conditioning event: $A_u$ depends on the data
  only through $E_{(k+1)}$, which is independent of $(W_1,\dots,W_k)$ by Lemma 2.
  Pathwise domination on an event does not by itself bound the rejection rate given that
  event: under an exactly exponential tail $H$ is convex on every realised range, yet
  conditioning on $\{W_1>\text{median}\}$ roughly doubles the rate. The level $u$ is a
  property of $F$ fixed in advance and unknown in practice; $A_u$ is a device of the
  analysis, not something the test checks.
- *Scale and location.* The statistic is invariant under $X\mapsto aX+b$ with $a>0$.
  The condition A2′ is invariant too, so nothing depends on the score scale.
- *Discrete scores.* The proof needs $F$ continuous. Ties among the denominator scores
  shrink the denominator and can make the test fire too often. BM25 scores are discrete;
  the experiments treat them as a stress case.

## 4. When Proposition 2 stops holding

### 4.1 Decreasing-hazard tails over-fire

If $H$ is concave on $[u,x^*)$, then $\varphi$ is convex on $I$ and every inequality in
Step 3 reverses, with $c=\varphi'_+(E_{(j+1)})$ again. Hence $T_j\ge T_j^{E}$ almost
surely on $A_u$, and
$$\Pr(T_j\ge t\mid A_u)\ge S_{j,k}(t).$$
The test over-fires. Equality holds only if $\varphi$ is affine on the realised range,
which is the exponential case.

### 4.2 Mixtures of two log-concave components

Real memories cluster by topic, so a query's null scores may be a mixture. Let
$\bar F=(1-\varepsilon)\bar G_0+\varepsilon\bar G_1$ with component hazards $h_0,h_1$.
Define the posterior weight $w(x)=(1-\varepsilon)\bar G_0(x)/\bar F(x)$, which is the
probability that an item exceeding $x$ belongs to component 0.

**Identity.** Wherever the densities are differentiable,
$$h=w\,h_0+(1-w)\,h_1,\qquad
h'=w\,h_0'+(1-w)\,h_1'-w(1-w)\,(h_0-h_1)^2 .$$

*Proof.*
- $h=f/\bar F=\big((1-\varepsilon)g_0+\varepsilon g_1\big)/\bar F=w h_0+(1-w)h_1$.
- $(\log w)'=-h_0+h$, so $w'=w(h-h_0)=-w(1-w)(h_0-h_1)$.
- Differentiating $h$ and substituting $w'$ gives the second identity. $\square$

**Consequences.**

1. Even when both components are IFR ($h_0',h_1'\ge0$), the mixture hazard decreases
   wherever
   $$w(1-w)\,(h_0-h_1)^2>w\,h_0'+(1-w)\,h_1'.$$
   This happens in the transition band where the top scores switch from one component to
   the other ($w$ near $1/2$) when the component hazards differ enough there.
2. Let $u^*$ be the infimum of the levels $u$ with $H$ convex on $[u,x^*)$. If
   $u^*<x^*$, Proposition 2(3) at $u=u^*$ gives
   $$\mathrm{FRR}\le\alpha+(1-\alpha)\Pr\big(\mathrm{Bin}(N,\bar F(u^*))\le k\big).$$
   - For a **fixed** mixture ($\varepsilon$ and both components held fixed) the second
     term tends to 0 as $N\to\infty$, so the test is asymptotically valid.
   - At finite $N$ an excess over $\alpha$ can only come from the event
     $\{X_{(k+1)}<u^*\}$, where the top $k+1$ scores are not all above the non-convex
     band. The pathwise domination can break whenever the realised range
     $[X_{(k+1)},X_{(1)}]$ meets the band. In the configurations that over-fire, the top
     block typically straddles the band: $X_{(k+1)}$ lies below it and $X_{(1)}$ above it.
   - If instead the expected number $\varepsilon N$ of higher-component items is held
     fixed as $N$ grows, $u^*$ moves with $N$, the second term does not vanish, and there
     is no asymptotic protection.
   - At the sizes where Step 1 finds over-firing, the bound is close to 1: correct but
     vacuous.
3. *Two equal-variance Gaussians.* For $f=(1-\varepsilon)\phi(x)+\varepsilon\phi(x-\mu)$,
   $$(\log f)''=-1+\mu^2\,p(1-p)\le-1+\mu^2/4,$$
   where $p\in(0,1)$ is the posterior weight of the second component at $x$. So for
   $\mu\le2$ the mixture density is log-concave **for every** $\varepsilon$, $H$ is
   convex on $\mathbb R$ (Section 0.1), and Proposition 2(4) gives validity at every
   finite $N$. A decreasing-hazard band can appear only for $\mu>2$, and whether it does
   depends on $\varepsilon$: $\mu=2.5$ with $\varepsilon=0.5$ has none.

**Which configurations are dangerous.** Write $K$ for the number of higher-component
items among the top $k+1$. The gap between the two components enters $D_K$, which is in
the numerator of $T_j$ when $K\le j$ and in the denominator when $K>j$. At large
separation the danger is therefore $K\le j$; for $R_k=T_1$ it is a single item far above
the rest. At moderate separation the danger extends a few items beyond $j$, because a
small cluster's own spacings are wide. Larger clusters make the test conservative. These
are statements about the mechanism, checked by simulation in Section 4.3; they are not
proved bounds.

**Fixed-size clusters.** If exactly $m$ items come from the higher component (a
deterministic cluster, such as one session of $m$ turns), the scores are not identically
distributed and A1 fails, so no proposition applies. Step 1 measures this case directly
(Section 4.3).
It is the closest synthetic analogue of a memory where one session is about the query's
topic but none answers it.

### 4.3 Where it stops holding: the Step 1 map

All figures are from `research/abstention/results/step1/SUMMARY.md` (1e5 trials per
cell; rates at $k=20$, $j=1$, $\alpha=0.05$ unless stated). "Significant" means
one-sided, family-wise level 0.01 (Bonferroni over all rows of the table).

- **Globally log-concave nulls never over-fire.** Sixteen families (exponential,
  Gaussian, logistic, Gumbel max and min, uniform, Weibull 1.05/1.5/3, Gamma 2, four Beta,
  cosine to a uniform direction in $d=16,64,384$), $N$ from $k+1$ to $10^6$,
  $k\in\{10,20,50\}$, $j\in\{1,\lfloor k/2\rfloor,k-1\}$, four levels: 4,416 rows,
  largest z $+2.99$, none significant. The pathwise inequality $T_j\le T_j^E$ held on all
  $1.104\times10^8$ sampled paths.
- **How conservative.** Near-exponential IFR tails are close to exact (logistic and
  Gumbel: FRR/α ≈ 1.0 from $N=10^3$). Light-tailed nulls are conservative and approach
  α only slowly: Gaussian FRR/α is 0.13, 0.51 and 0.71 at $N=10^2,10^4,10^6$, and the
  $d=384$ cosine is 0.12, 0.50 and 0.65. Bounded-support nulls with a density vanishing
  at the endpoint never fire (uniform, Beta(2,2): 0.00).
- **Decreasing-hazard tails over-fire**, as Section 4.1 says: up to about 5α for
  Pareto(3) and Student-$t_3$; the reversed pathwise inequality held on all
  $3.07\times10^7$ paths checked in the decreasing-hazard region. Student-$t_3$ is
  conservative at $N=21$ (0.25α), because its top scores are not yet in the far tail.
- **Mixtures.** No over-firing when the mixture is IFR on the whole line, including every
  equal-variance mixture with $\mu\le2$ (consequence 3). Significant over-firing only
  for location mixtures with $\mu\ge2.5$ and a small weight ($\varepsilon\le10^{-3}$
  at $\mu=2.5,3$; $\varepsilon\le10^{-2}$ at $\mu\ge4$), and for scale mixtures with
  $s\ge1.5$ and $\varepsilon\le10^{-2}$ ($\le10^{-1}$ at $s\ge2$). The worst FRR/α
  is 1.16, 1.56, 3.16, 5.53 and 7.24 at $\mu=2.5,3,4,5,6$. It peaks where
  $\varepsilon N$ is about 1 to 10, that is, when about one item from the far component
  is expected in memory. No row of 4,488 exceeded the Proposition 2(3) bound by more
  than three standard errors, but the bound equals 1.000 wherever over-firing occurs.
- **Fixed clusters** (exactly $m$ items from $N(\mu,1)$). A single far item ($m=1$,
  $\mu\ge4$) makes the test fire often (0.32 at $\mu=4$, 0.65 at $\mu=5$, $N=500$);
  this is the configuration the test is built to detect. At moderate separation
  ($\mu=3$), clusters of 1 to 20 items fire at up to 0.099 (about 2α). At large
  separation, clusters of five or more items almost never fire (0.002 for $m=5$,
  $\mu=5$, $N=500$), because the gap falls in the denominator.

In words: Proposition 2 stops holding exactly when the null is not log-concave in the
range that the top $k+1$ scores occupy, and in the mixture case that means a handful of
items from a component well separated from the rest. Whether such a firing is a false
retrieval depends on whether that component is related to the query, which is the
Category II question of the proposal; the propositions cannot decide it.

## 5. Proposition 3 (drift of a fixed threshold)

**Statement.** Under A1 for each query, the false-retrieval rate of the rule "fire if
$X_{(1)}>\tau$" on a memory of $N$ items is
$$\mathrm{FRR}_\tau(N)=1-\mathbb E_q\big[F_q(\tau)^N\big].$$
Suppose $\tau$ is calibrated so that $\mathrm{FRR}_\tau(N_0)=\alpha$, and put
$a_q=F_q(\tau)^{N_0}\in[0,1]$, so that $\mathbb E_q[a_q]=1-\alpha$. Then for all real
$m=N/N_0\ge1$,
$$\alpha\le\mathrm{FRR}_\tau(N)=1-\mathbb E_q\big[a_q^{m}\big]\le1-(1-\alpha)^{m}.$$
The rate is non-decreasing in $N$. The upper bound holds with equality when $a_q$ is the
same for all queries.

*Proof.*
- The maximum of $N$ independent draws from $F_q$ is at most $\tau$ with probability
  $F_q(\tau)^N=a_q^{m}$.
- *Lower bound and monotonicity:* $0\le a_q\le1$ and $m\ge1$ give
  $a_q^{m}\le a_q$, and $a_q^m$ is non-increasing in $m$.
- *Upper bound:* $x\mapsto x^m$ is convex on $[0,1]$, so Jensen's inequality gives
  $\mathbb E[a_q^m]\ge(\mathbb E a_q)^m=(1-\alpha)^m$. $\square$

**Remarks.**
- The statement concerns thresholds on the **top score**. It does not apply to
  differences such as the margin $X_{(1)}-X_{(2)}$.
  - The margin is $\varphi(E_{(2)}+W_1)-\varphi(E_{(2)})$ with $W_1$ independent of
    $E_{(2)}$ (Lemma 2).
  - If the tail is exponential on the whole support (or conditionally on
    $X_{(2)}\ge u$), the margin is exponential with scale $\sigma_q$ for every $N$, so a
    margin threshold does not drift with $N$. It is miscalibrated per query when
    $\sigma_q$ varies, but its average rate $\mathbb E_q[e^{-\tau/\sigma_q}]$ does not
    depend on $N$.
  - If $H$ is convex on the whole support, $\varphi$ is concave and $E_{(2)}$ is
    stochastically increasing in $N$, so the margin is stochastically non-increasing in
    $N$: a margin threshold becomes more conservative and loses power. The margin tends
    to 0 when the hazard diverges (Gaussian, roughly like $1/\sqrt{2\log N}$; bounded
    supports), and to an exponential law when the hazard has a finite limit (logistic,
    Gumbel), where the drift is negligible.
  - If $H$ is convex only above $u$, these statements hold conditionally on
    $X_{(2)}\ge u$; at small $N$ the margin can grow with $N$.
- If $\tau$ is set by split-conformal calibration, the realised rate at $N_0$ is a random
  quantity near $\alpha$. Replace $\alpha$ by that realised rate.

**Remark added 2026-12-06 (PROPOSAL.md, Amendment 2, Section 8.2.2): growth by pool
items.** The experiments do not grow a memory from its own haystack. An I-a memory starts
from one haystack $h$ of query $q$ and grows by whole sessions from the split's pool, which
mixes many haystacks.

- *Law.* Let $F_{qh'}$ be the score CDF of query $q$ on haystack $h'$, put
  $a_{qh}(\tau)=F_{qh}(\tau)^{N_0}$, and let $n_{h'}$ items come from pool haystack $h'$, with
  $\sum_{h'}n_{h'}=(m-1)N_0$. If items are independent given their haystack,
  $$\mathrm{FRR}_\tau(mN_0)=1-\mathbb E\Big[a_{qh}(\tau)\prod_{h'}F_{qh'}(\tau)^{n_{h'}}\Big].$$
  Proposition 3 is the case $F_{qh'}=F_{qh}$ for every $h'$.
- *Independent pool items.* If the added items are independent draws from the pool CDF
  $\bar F_q=\mathbb E_{h'}F_{qh'}$, the rate is
  $1-\mathbb E_{q,h}\big[a_{qh}(\tau)\,\bar F_q(\tau)^{(m-1)N_0}\big]$. This is the form the
  corrected threshold C of the proposal estimates.
- *The lower bound survives.* Every factor lies in $[0,1]$, so the product is at most
  $a_{qh}$ and $\mathrm{FRR}_\tau(mN_0)\ge\mathrm{FRR}_\tau(N_0)=\alpha$.
- *The upper bound does not.* $x\mapsto x^{N_0}$ is convex, so
  $\bar F_q^{N_0}=(\mathbb E_{h'}F_{qh'})^{N_0}\le\mathbb E_{h'}a_{qh'}$: pool items fire
  more often than the $N_0$ maxima suggest, and $1-(1-\alpha)^m$ can be exceeded. Example:
  one query, half the haystacks with $a_h=1$ and half with $a_h=1-2\alpha$, so that
  $\mathbb E a_h=1-\alpha$. As $N_0\to\infty$ the pool rate tends to
  $1-(1-\alpha)(1-2\alpha)^{(m-1)/2}$, which exceeds $1-(1-\alpha)^m$ for every $m>1$,
  because $(1-2\alpha)^{1/2}<1-\alpha$. At $N_0=490$, $\alpha=0.05$ it is 0.4087 against
  0.4013 at $m=10$.
- *Whole sessions fire no more often than independent items.* Suppose the haystack
  effects are independent across pool haystacks and of $h$, and the items of one session
  share its haystack. Then $\mathbb E\prod_{h'}F_{qh'}^{n_{h'}}=\prod_{h'}\mathbb E
  F_{qh'}^{n_{h'}}\ge\prod_{h'}\bar F_q^{\,n_{h'}}$ by Jensen's inequality, so the rate under
  growth by whole sessions is at most the independent-items rate. A threshold set by the
  independent-items form errs towards firing less.
- Checked numerically in `docs/research/amendment2/review1/proofs_remark_check.py`. Its log
  gives the example at $m\in\{3,10,30,100\}$, and the session inequality, exact in
  expectation, for sessions of 10 and 50 items.

## 6. Proposition 4 (capacity under an exponential tail)

**Setting.** There are $n=N-1$ null items and one related item with score $g$. The null
distribution has an exponential tail (A2) with scale $\sigma$. The hardness is
$x=\bar F(g)$, and $\lambda=n x$. The event of interest $\mathcal E_N$ is "the related
item ranks first and the $j=1$ test fires", where the test uses the related item as
$X_{(1)}$.

**Statement.** Let $n\to\infty$ with $\lambda$ fixed, so that $g\to\infty$. Then
$$\Pr(\mathcal E_N)\to\pi_{k,\alpha}(\lambda)=\mathbb E\Big[Q_k\Big(\lambda\,\exp\big(r_\alpha\bar V+\textstyle\sum_{i=1}^{k-1}Y_i/i\big)\Big)\Big],$$
where:
- $Y_1,\dots,Y_{k-1}$ are independent $\mathrm{Exp}(1)$;
- $\bar V=\frac1{k-1}\sum_{i=1}^{k-1}\frac{i+1}{i}\,Y_i$;
- $r_\alpha=(k-1)(\alpha^{-1/(k-1)}-1)$;
- $Q_k(y)=\Pr(\mathrm{Gamma}(k,1)\ge y)=e^{-y}\sum_{m=0}^{k-1}y^m/m!$.

The limit depends only on $k$, $\alpha$ and $\lambda$. Moreover
$\pi_{k,\alpha}(\lambda)\to e^{-\lambda/\alpha}$ as $k\to\infty$. Plain top-1 retrieval
succeeds with probability $\Pr(\text{related ranks first})\to e^{-\lambda}$.

*Proof.*

**Step 1: reduce to the top uniforms.** Transform the nulls by Lemma 1:
$E=H(X)\sim\mathrm{Exp}(1)$ and $U=e^{-E}\sim U(0,1)$. Let
$U_{(1)}<\dots<U_{(k)}$ be the $k$ smallest of the $n$ uniforms; they correspond to the
$k$ largest nulls.

Write $\Gamma_i=\epsilon_1+\dots+\epsilon_i$ for independent $\epsilon_i\sim\mathrm{Exp}(1)$.
Then $(U_{(1)},\dots,U_{(k)})\overset{d}{=}(\Gamma_1,\dots,\Gamma_k)/\Gamma_{n+1}$
exactly, so $nU_{(i)}\to\Gamma_i$ almost surely by the law of large numbers.

The probability that the $k$ largest nulls are all above $u$ tends to 1, and $g$
eventually exceeds $u$. On that event, in units of $\sigma$:

- the related item ranks first iff $x<U_{(1)}$, iff $nU_{(1)}>\lambda$;
- $D_1/\sigma=H(g)-E_{(1)}=\log(nU_{(1)}/\lambda)$;
- for $2\le i\le k$, the $i$-th largest score overall is the $(i-1)$-th largest null, so
  $D_i/\sigma=i\log\big(U_{(i)}/U_{(i-1)}\big)$.

The test fires iff
$$\log\big(nU_{(1)}/\lambda\big)\ \ge\ r_\alpha\,\frac1{k-1}\sum_{i=2}^{k}i\log\frac{U_{(i)}}{U_{(i-1)}} .$$
This already implies $nU_{(1)}>\lambda$, because the right side is positive.

**Step 2: pass to the limit.** The event is a continuity set of the limit law. By the
almost-sure convergence above, its probability converges to
$$\Pr\big(\Gamma_1\ge\lambda\,e^{r_\alpha\bar V}\big),\qquad
\bar V=\frac1{k-1}\sum_{i=1}^{k-1}(i+1)\log\frac{\Gamma_{i+1}}{\Gamma_i}.$$

**Step 3: factorise.** By Malmquist's theorem, the ratios $B_i=\Gamma_i/\Gamma_{i+1}$,
$i<k$, are independent $\mathrm{Beta}(i,1)$ and independent of
$\Gamma_k\sim\mathrm{Gamma}(k,1)$.

To see this: given $\Gamma_k$, the vector $\Gamma_{1:k-1}/\Gamma_k$ is a vector of
ordered uniforms. Changing variables $b_i=u_i/u_{i+1}$ turns the density $(k-1)!$ into
$\prod_i i\,b_i^{i-1}$.

Put $Y_i=-i\log B_i\sim\mathrm{Exp}(1)$. Then $\log(\Gamma_{i+1}/\Gamma_i)=Y_i/i$ and
$\Gamma_1=\Gamma_k\prod_iB_i=\Gamma_k e^{-\sum_iY_i/i}$. Conditioning on $Y$ and using
the independence of $\Gamma_k$ gives the formula.

**Step 4: large $k$.**
- $\mathbb E\bar V=1+H_{k-1}/(k-1)\to1$ and $\mathrm{Var}\,\bar V\to0$, so $\bar V\to1$
  in probability. Here $H_{k-1}$ denotes the harmonic number.
- $r_\alpha\to-\log\alpha$.
- In the representation $\Pr(\Gamma_1\ge\lambda e^{r_\alpha\bar V})$, the variable
  $\Gamma_1\sim\mathrm{Exp}(1)$ does not depend on $k$. The threshold converges in
  probability to $\lambda/\alpha$, and the law of $\Gamma_1$ is continuous, so the
  probability converges to $e^{-\lambda/\alpha}$. No independence between $\Gamma_1$ and
  $\bar V$ is needed. $\square$

**Remarks.**
- *Finite $k$ is far from the limit, in both directions.* At $k=50$ and $\alpha=0.05$,
  $\pi=0.702$ at $\lambda=0.01$ against the limit $0.819$, but $0.045$ at
  $\lambda=0.2$ against $0.018$ (Step 1 table). No single effective threshold describes
  finite $k$, which is why $\pi_{k,\alpha}$ is tabulated instead of using the limit.
- *Exact finite-$N$ version for purely exponential nulls.* For every $n$, the same
  computation holds with $\Gamma_1$ replaced by $\Gamma_1\,n/\Gamma_{n+1}$, where
  $\Gamma_{n+1}=\Gamma_k+G'$ and $G'\sim\mathrm{Gamma}(n+1-k)$ is independent. Step 1
  checks the limit against brute-force and exactly sampled simulations instead.
- *Log-concave nulls: an upper reference.* Suppose $H$ is convex on
  $[X^{\mathrm{null}}_{(k)},g]$, for instance on the whole support. On the event that the
  related item ranks first, put $c=\varphi'_+(E_{(1)})$, where $E_{(i)}$ are the
  transformed nulls. Step 3 of Proposition 2 gives
  $D_1=\varphi(H(g))-\varphi(E_{(1)})\le c\,(H(g)-E_{(1)})$ and, for $i\ge2$,
  $D_i\ge c\,i\,(E_{(i-1)}-E_{(i)})$. So $R_k\le R_k^{E}$ pathwise, and the event
  "related first" is the same for both. Hence
  $\Pr(\mathcal E_N)\le P_n^{\exp}(\lambda)$, the exact finite-$n$ probability for
  exponential nulls with the same $\lambda$, which tends to $\pi_{k,\alpha}(\lambda)$.
  Step 1 finds Gaussian and $d=384$ cosine nulls well below $\pi$ (for $k=20$,
  $\lambda=0.05$: 0.091 at $n=10^3$ and 0.182 at $n=10^7$, against $\pi=0.253$). We
  do not prove whether they converge to $\pi$.
- *Several related items.* With several related items, $\pi$ is not a bound in either
  direction. Two related items that score alike mask each other and lower the
  probability. An extra related item near rank $k+1$ raises $X_{(k+1)}$, shrinks
  $D_k$ and the denominator, and makes the test fire more often.

## 7. The block statistic

Propositions 1 and 2 were proved for general $j$. Conditionally on $A_u$,
$T_j\sim F(2j,2(k-j))$ under A2 above $u$, and $\Pr(T_j\ge t\mid A_u)\le S_{j,k}(t)$
under A2′ above $u$. Unconditionally, the exact law holds when the tail is exponential on
the whole support, and validity holds when A2′ holds on the whole support; otherwise add
$(1-\alpha)\Pr(\mathrm{Bin}(N,\bar F(u))\le k)$, as in Proposition 2(3).

For several $j$ at once with a common $k$, the union bound gives
$\Pr(\min_j J\,p_j\le\alpha\mid A_u)\le\alpha$ under A2′ above $u$, over $J$ block
sizes. The same unconditional qualification applies, and the combination is
conservative, not exact, under A2.

## 8. What the results do not cover

- **Dependence between items.** Turns of one session are not independent given the
  query. A1 may fail, and none of the propositions then applies. Only experiments can say
  what happens.
- **Fixed topical clusters.** See Section 4.2. A1 fails and the test can fire. Whether
  such a firing is "false" depends on whether the cluster is related to the query, which
  is the Category II question of the proposal, Section 3.
- **Discrete scores and ties.** See the remarks to Proposition 2.
- **Category II.** "Related but not answering" is outside every statement here.

## 9. Corrections to the proposal

1. Proposition 2 is now stated for general $j$ and in three strengths: pathwise,
   conditional at every finite $N$, and unconditional. The unconditional bound is
   sharpened to $\alpha+(1-\alpha)\Pr(\mathrm{Bin}(N,\bar F(u))\le k)$.
2. The tail condition A2′ is defined as convexity of $H$ on $[u,x^*)$, with a
   distribution list. The proposal's wording ("convex above $u_q$") is consistent with
   this.
3. Proposition 3 is restricted explicitly to thresholds on the top score; the margin
   behaves differently (Section 5, remarks).
4. Proposition 4 now has an explicit finite-$k$ formula for $\pi_{k,\alpha}$, an
   expectation over $k-1$ i.i.d. exponentials computed by Monte Carlo (standard error at
   most $1.1\times10^{-3}$ in Step 1). It replaces "tabulated by simulation".
5. Proposition 1 is stated conditionally on $A_u$. The proposal (Section 5.3) says
   "FRR = α exactly, for every N" with FRR defined unconditionally. That holds only when
   the tail is exponential on the whole support. Otherwise the unconditional rate can be
   above or below α: Step 1 measures 0.094 at $k=5$, $N=6$ and 0.002 at $k=10$, $N=13$,
   for a null exponential above $u=0$ only, at $\alpha=0.05$.
6. Propositions 1 and 2 are stated and proved for every block size $j$, not only $R_k$.
7. The proposal (Section 5.4) says the large-$k$ limit of Proposition 4 was off by up to
   0.11 at $k=50$. On the Step 1 grid at $\alpha=0.05$ the largest gap is 0.127
   ($\lambda=0.02$: 0.543 against 0.670).
8. An adversarial review of the first draft of this file was made in five independent
   passes, and each flagged item was then re-derived or re-simulated in two further
   checks. It found no error
   in the statements or proofs of Lemmas 1–2 and Propositions 1–4, and no counterexample
   to Proposition 2(4). It found these errors in the surrounding claims, all corrected
   here:
   - Section 7 had dropped the conditioning on $A_u$.
   - Section 4.2 placed mixture failures at "$X_{(k+1)}$ in the band" instead of on
     $\{X_{(k+1)}<u^*\}$, and stated asymptotic validity without "for a fixed mixture".
   - Section 6 claimed several related items make $\pi$ an upper bound, and gave a
     wrong "$29\lambda$" heuristic.
   - Proposition 2(4) relied on "$A_u$ has probability one" without the $u=-\infty$
     convention.
   - The decreasing-hazard list included Student-$t$ and "every mixture of exponentials"
     without qualification.
   - The margin remarks of Proposition 3 lacked their conditions.
   Wording fixes: the domain $t\ge0$, "almost surely" in Proposition 1, the inverse in
   Step 1, and the heading of Proposition 2(2).
