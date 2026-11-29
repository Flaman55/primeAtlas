# Module: research (Research tab)

Five analyses grouped by the shape of the question: square intervals (Legendre, Oppermann, Brocard),
prime-generating polynomials (Landau, Euler, Bunyakovsky), Goldbach (strong and weak), prime gaps
(Andrica, Firoozbakht, Cramer overlays) and pi(x) approximations (li(x), R(x)). Each is a UI tab plus a
pure-logic window module. A sixth sub-tab, Irreducibility, computes the definitions of the
Irreducibility repository (Lean 4) on the user's input in seven sub-tabs: radices and interval atoms,
comparison of numbers in block layouts, residues read from sech combs, ranges of a layout,
arithmetic on residues, primality read from residues, and multiplicative counting modulo q.

## Files

| Part | Files |
|---|---|
| Square intervals | `primeatlas/research/research_squares_tab.py`, `research_squares.py`, `squares_window.py` |
| Polynomials | `research_polynomials_tab.py`, `polynomials_window.py` |
| Goldbach | `research_goldbach_tab.py` and its mixins, `research_goldbach.py`, `goldbach_window.py`, `goldbach_paging.py` |
| Gaps | `research_gaps_tab.py`, `gaps_window.py` |
| pi(x) | `research_pi_approx_tab.py`, `pi_approx_window.py` |
| Run ceilings | `research_ceiling.py` (`CeilingError`, `ceiling_message`), `research_const.py` (`MAX_ROWS`) |
| Irreducibility | `research_irreducibility_tab.py`; views `irreducibility_radices_view.py`, `irreducibility_compare_view.py`, `irreducibility_comb_view.py`, `irreducibility_ranges_view.py`, `irreducibility_arith_view.py`, `irreducibility_primality_view.py`, `irreducibility_multiplicative_view.py`; shared `irreducibility_numbers.py`, `irreducibility_widgets.py`, `irreducibility_draw.py`, `irreducibility_cases_window.py`; residue side `irreducibility_core.py`, `irreducibility_residues.py`, `irreducibility_comb.py`, `irreducibility_multiplicative.py`; value side `irreducibility_layout.py`, `irreducibility_ops.py`, `irreducibility_rhythm.py`, `irreducibility_primality.py`, `irreducibility_selftest.py` |

## Contract

| In | Out |
|---|---|
| ranges or formulas, a data source (stored archive or computed) | result tables, verdicts or measurements, CSV export |

The archive data source reads stored windows; a missing range is offered to the Generation tab
(Goldbach through `offer_generate_missing_range`). pi(x) can query primecount through WSL.

## Run ceilings

Every run checks its ceilings before the costly part (a sieve, a storage read, the full list of
values) and refuses with a dialog in the app's language; the button comes back, and the previous
result, its page and the field texts stay. Polynomials, Squares and pi(x) raise `CeilingError`
(kind `primes`, `rows`, `interval_total` or `checkpoints`, the amount asked for or counted so
far, the ceiling) and the tab writes it with `ceiling_message` (texts `research.ceiling_*`).
Every value is arbitrary except where it comes from the sieve ceiling:

| Tool | Ceiling | Checked |
|---|---|---|
| Polynomials | at most `MAX_ROWS` = 10^6 values of n; f(n) at most `MAX_SIEVE_BOUND` = 2·10^8 (sieve and storage) | the row count before any f(n); f(n) one by one, stopping at the first value above |
| Squares | at most `MAX_ROWS` values of n; every bound at most `MAX_SIEVE_BOUND`; all intervals together at most `MAX_INTERVAL_TOTAL` = 10^9 numbers | the row count first; bounds one n at a time, stopping at the first over; Brocard sieves only the primes up to isqrt(`MAX_SIEVE_BOUND`) and one more (n_to up to 1662) |
| pi(x) | x_to at most `MAX_SIEVE_BOUND` (sieve and storage, not primecount); at most `MAX_CHECKPOINTS` = 10^5 checkpoints on every source | x_to, then the checkpoint count, before the list is built or the source runs |
| Goldbach Check window | n at most `WINDOW_N_CEILING`: 10^6 one touch per n, 10^4 all sums | before the sieve |
| Goldbach Visualize | n at most `BOTH_BASE_PMAX_CEILING` = 10^9 | before the storage read (the Pmax check after it stays) |
| Goldbach decompose | n at most `DECOMPOSE_N_CEILING` = 10^8 | before the storage read |

A ceiling is not a field maximum: the fields do not turn red above it. Squares counts the primes
of an interval with `bytearray.count` and treats a bound below 0 as 0.

Irreducibility has no data source. Its files split along one line: the residue side
(`irreducibility_core.py`, `irreducibility_residues.py`, `irreducibility_comb.py`,
`irreducibility_multiplicative.py`) mirrors `Defs.lean`, `SechComb.lean` and `Multiplicative.lean`
function by function (countMod, resid, mulCount, euclid, prodMod, gcdProd, radices,
evalMod, invMod, digitStep, toMixedRadix, compareRes, blockModulus, baseExtend, flatten,
compareBlocks, intervalAtoms, addRes ... addressRes, isPrimeRes) and never forms the product of
the moduli or uses a list of primes or a primality test; multiplicative counting multiplies by g
once per step and never takes a power; the value side (`irreducibility_layout.py`, `irreducibility_ops.py`, `irreducibility_rhythm.py`,
`irreducibility_primality.py`, `irreducibility_selftest.py`) turns numbers into block
representations, forms W and other lcm values, runs isPrimeRes in slices, and checks every result
against ordinary integers.

The rhythm of A ⊗ B (A, AB, AB², ...) and A^e (A, A², A³, ...) comes from the factorization of
W, not from walking the cycle: `irreducibility_rhythm.py` factors the block members by trial
division and, for every prime power p^k of W with a = v_p(A), takes (0, 1) when A = 0 mod p^k,
preperiod ceil((k − a)/b) and period 1 when p divides the step (b = v_p of the step), else
preperiod 0 and the order of the step modulo p^(k − a); the rhythm is the largest preperiod and
the lcm of the periods. At the field maxima it takes about 1.4 s.

| Sub-tab | In | Out |
|---|---|---|
| Radices and atoms | lo..hi (at most 1000 moduli, up to 50000) | one chip per modulus with its radix (radix > 1 marked); the interval atoms below lo and inside, each with its pair a, a + k |
| Comparison | A, B, each with a layout: blocks D and quotient blocks K (start, size, count) | the verdict from residues only, the common moduli with radix and both digits (the deciding one marked), one dial per block modulus, the integer check; random neighbours; a test of 1000 random pairs, every pair listed in a window |
| Comb reading | a, b in 2..200, scale s (raised to 3 when below) | C_a and C_b, the window from the last peak of C_b to a, the reading a mod b |
| Ranges | a layout of its own (or taken from A / B); a number n | W(D), W(K), W and the jump of W for each parameter moved by -3..+3; layouts fitted to n for block sizes 1..5, usable for A or B |
| Arithmetic | A, B (the Comparison fields), b, T, e, p, n | residues of A ⊕ B, A ⊖ B (overflow / underflow flag, period), A ⊗ B (preperiod, period), A ⊘ b (exact, modulo W or none), the address (i, k) when T divides W, A^e (rhythm), appended powers of p; each with the integer check; a test of 450 random operations, every operation listed in a window |
| Primality | A with its layout (the Comparison fields), fuel (1 to 10^9 divisors, default 10^6) | the verdict of isPrimeRes (prime: m reached A or m² > A; composite: the divisor m, or A < 2; no answer: fuel used up or stopped), the step count, the first and last 10 steps (m, m vs A, m² vs A, A mod m), the integer check (Miller-Rabin); a note when (isqrt(A) + 1)² ≥ W, where the run may go on up to A, and Fit for primality, which sets W above (isqrt(A) + 1)²; a test of 1000 numbers, every number listed in a window |
| Multiplicative counting | q (2 to 10^5), g (auto or 1..q - 1), N (any size) | the order of g (Auto: the smallest g of the largest order among 1..100, the least primitive root for a prime q, a note when none has order q - 1); whether g^t mod q and t mod (q - 1) are equal at the same pairs of steps, or the first differing pair; N mod q and the step t reaching it (discrete logarithm); N a square mod q by the parity of t, given only when g has order q - 1, q > 2 and q ∤ N; the integer check (q prime by Miller-Rabin, Euler's criterion); the cycle table (every step up to 200, else the first 20, the step with 2 around it, the last 3); for q ≤ 101 the sech comb of modulus q - 1 over two cycles with the returns to 1 marked; a test of 1000 random primes q and N, every case listed in a window |

A test opens a window (`CasesWindow`) with one row per case: the task, the result read from
residues (turned back into a number only for display), the integer result in the same notation and
whether they agree, with an 'only errors' filter; the selected row shows its moduli and the residues
(or, for a comparison, radices and mixed-radix digits) below the list. A second run refreshes the
open window.

Every sub-tab computes synchronously, on opening and on its buttons, within the bounds named
above (and `MAX_START`, `MAX_SIZE`, `MAX_COUNT` of `irreducibility_numbers.py`,
`MAX_EXPONENT` of the Arithmetic view); errors go to the sub-tab, not a dialog. A^e is checked
against A^e mod W; its digits line is exact when A^e fits W, else about floor(e·log10 A) + 1
digits, and A^e is formed only when it can fit (`irreducibility_ops.power_size`). Primality is the
exception: it runs only on its button, in slices of about 50 ms (`SLICE_SECONDS`) scheduled by
the Tk event loop, so the window stays responsive and Stop can end the run; Check primality
during a run starts over, and closing the view cancels the run.

## Parameters and texts

Texts `research_*`. Irreducibility remembers every input field under `research.irreducibility.*`
(A, B and their layouts, the range, the comb, the Ranges layout and n, the Arithmetic parameters,
the Primality fuel) and computes them when the tab is built, except Primality.

## Refused fields

Every action below first refuses a red field it reads (`number_field.refuse_problem`), after its
"already running" guard, with exactly the fields it reads; a refusal changes no page and opens
no window:

| Action | Fields |
|---|---|
| Gaps Run | n from, n to |
| Squares Run | required count, n from, n to |
| Polynomials Run | n from, n to |
| pi(x) Run | x from, x to, step |
| Goldbach Run | n |
| Goldbach Visualize | n; the Visualize window's "from" while that window is open |
| Visualize window: Check | "to", "from" |
| Visualize window: row Previous, Next | "from" |
| Visualize window: row Go | its page, "from" |
| Visualize window: old base Go | its page |
| Visualize window: decompose | its n (after the "no window checked yet" message) |
| Decomposition list: Go | its page |
| Irreducibility, Radices: Build | from, to |
| Comparison: Compare | A, B and both layouts |
| Comparison: Random neighbours | both layouts |
| Comparison: Fit to number | the side's number, its block sizes |
| Comb reading: Draw | a, b, scale |
| Ranges: Show ranges | the six layout fields |
| Ranges: Take from A / B | the six layout fields, after the side's layout is copied in |
| Ranges: Find layouts | n |
| Arithmetic: A ⊕ B, A ⊖ B, A ⊗ B | A, B |
| Arithmetic: A ⊘ b, A mod_R T, A^(e), Append powers of p | A and the operation's fields |
| Arithmetic: Fit to number | the side's number |
| Primality: Check primality | A, fuel |
| Primality: Fit for primality | A |
| Multiplicative counting: Count | q, g, N |

A field's minimum is the lowest value its action accepts: Gaps and Squares 1, Polynomials 0,
pi(x) x from/to 2 and step 1, Goldbach n and the window's "to" 2, the window's "from" and
decompose 4, every page field 1. A Visualize window opened by Visualize reads its "from" from
its remembered text; `_goldbach_queue_viz` checks that value with its own message.

In Irreducibility, Enter in a field runs the same command as its button
(`irreducibility_widgets.refusing`); the computation a view runs when the tab is built calls the
view's method itself and writes its own message for a bad value. The layout of A and B lives in
the Comparison fields: Arithmetic and Primality read it but do not refuse it (it is not their
field) and keep their message. Minima: A, B and N 0, layout starts 2 and sizes and counts 1
(`irreducibility_numbers.LAYOUT_MINIMA`, also used by `parse_params`), radices from/to 1,
comb a/b 2, Ranges n 1, Arithmetic b 1, T 2, e 1, p 2, n 1, Primality fuel 1, Multiplicative
q 2 and g 1. The comb scale has no minimum: Draw raises a smaller one to the proved scale.

## Kept data

None.

## Specs and tests

`test_research_squares_tab`, `test_research_polynomials_tab`, `test_research_gaps_tab`,
`test_research_pi_approx_tab`, `test_goldbach_worker`, `test_squares_window`, `test_polynomials_window`,
`test_gaps_window`, `test_pi_approx_window`, `test_irreducibility_core`,
`test_irreducibility_blocks`, `test_research_irreducibility_tab`, `test_field_refusal_app`
(refused fields and minima).



## Known gaps

- The run ceilings are fixed values; no field or Settings entry changes them yet, and no field
  turns red above one. The Gaps tab's sieve ceiling message is English only.
- A layout with a block modulus above `LIMIT_BLOCK` (the info line warns about it) slows the
  residue arithmetic itself: at the field maxima building A and B on the common moduli takes
  several seconds, on the GUI thread.
