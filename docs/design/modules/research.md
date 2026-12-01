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
| Run ceilings | `research_ceiling.py` (`CeilingError`, `ceiling_message`), `research_const.py` (defaults), `research_dynamic.py` (values in use), `research_limits.py` (names, check, apply, saved values) |
| Formula fields | `research_formula.py` (`compile_formula`, `FormulaError`, `formula_message`) |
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
result, its page and the field texts stay. Gaps, Polynomials, Squares and pi(x) raise
`CeilingError` (kind `primes`, `rows`, `interval_total` or `checkpoints`, the amount asked for or
counted so far, the ceiling) and the tab writes it with `ceiling_message` (texts
`research.ceiling_*`).

The ceilings are read at call time from `research_dynamic`. They start at their defaults in
`research_const` and Settings > Limits changes them (1 to `LIMIT_FACTOR` = 100 × the default,
saved in `app_settings.json` as `research_limits`, applied at startup by
`research_limits.apply_saved`). Every default is arbitrary:

| Ceiling (`research_dynamic`) | Default | Tool, checked |
|---|---|---|
| `SIEVE_BOUND` | 2·10^8 | Gaps: the first sieve bound for p_(n_to+1); pi(x): x_to (sieve and storage, not primecount); Polynomials: f(n) one by one, stopping at the first above; Squares: every bound, one n at a time (Brocard sieves only the primes up to isqrt of it and one more) |
| `MAX_ROWS` | 10^6 | Polynomials, Squares: values of n, before any f(n) or bound |
| `INTERVAL_TOTAL` | 10^9 | Squares: numbers in all intervals together |
| `CHECKPOINTS` | 10^5 | pi(x): checkpoints on every source, before the list is built |
| `WINDOW_N_TOUCH_ONCE`, `WINDOW_N_ALL_COMBINATIONS` | 10^6, 10^4 | Goldbach Check window: n, on Run before the job starts |
| `DECOMPOSE_N` | 10^8 | Goldbach decompose: n, before the storage read |

Goldbach Visualize stops at `BOTH_BASE_PMAX_CEILING` = 10^9, the verified both-base range, which
is fixed.

## Field maxima

The range fields turn red above the largest value their tool can run under the current ceilings,
and Run refuses them like any red field (Refused fields below). A preset, mode or source change
re-checks the fields at once, and so does Apply in Settings > Limits (`number_field.refresh_all`):

| Field | Maximum (at the default ceilings) |
|---|---|
| Gaps n from, n to | `gaps_window.max_n_to(SIEVE_BOUND)`: 10,551,290 |
| Polynomials n from, n to | `polynomials_window.max_n`: Landau 14,142, Euler 14,141; custom none |
| Squares n from, n to | `squares_window.max_n`: Legendre and Oppermann 14,141, Brocard 1,662; custom none |
| pi(x) x from, x to | `SIEVE_BOUND` with sieve or storage; `PRIMECOUNT_MAX_X` = 2^63 − 1 with primecount |
| Goldbach n | 10^9 (Visualize's ceiling); Check window refuses past its mode's ceiling on Run |
| Visualize window "to", "from" | 10^9, 10^9 − 2 |
| Decompose n | `DECOMPOSE_N` |

pi(x) step and Squares required count have no maximum. primecount answers in calls of at most
`PRIMECOUNT_BATCH` = 1000 checkpoints (`pi_approx_window.pi_in_batches`), since one call is one
wsl.exe command line, limited to 32,767 characters.

## Formula fields

f(n) in Polynomials and a(n), b(n) in Squares are read by `research_formula.compile_formula`: n,
whole numbers, `+ - * / // % ^ **` (`^` is a power) and parentheses. The checked expression is
compiled into a function whose powers, products and divisions are guarded: a value past
`number_text.MAX_DIGITS` (100,000 digits) is refused before it is computed, `/` divides exactly
and a fraction is refused naming n, and so is a division by zero. Other names, calls, attributes,
floats and comparisons are refused before any value. Run computes the formula at n_from before
the job starts; a refusal later in the range ends the job with the same message
(`research.formula_*`, `formula_message`).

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
digits, and A^e is formed only when it can fit (`irreducibility_ops.power_size`).

The layout maxima (`LAYOUT_MAXIMA`: starts 10^6, sizes 50, counts 150) hold every computation of
Comparison, Ranges and Arithmetic within about 1.5 s on D and K disjoint, the slowest case; a
value past one turns the field red. The residue side keeps this near-quadratic cost low:
`to_mixed_radix` keeps, for every later modulus, the residues of the radices' product and of the
value and updates them once per digit (the same digits as `digit_step` folded, which stays as
the Lean definition); `base_extend` runs Horner's rule on all targets at once. The value side
takes every lcm block by block and then pairwise in a tree, reduces a number modulo each
block's lcm before its members, grows W block by block in Fit and shares block lcms between the
sweep's cells. The block lists of Arithmetic, Primality and Ranges write a block of more than 5
moduli as {first…last} and a list of more than 8 blocks as its first 3 and last 2 blocks with
the count: Tk lays out a long wrapped label for seconds.

Primality is the exception to synchronous computing: it runs only on its button, in slices of about 50 ms (`SLICE_SECONDS`) scheduled by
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
decompose 4, every page field 1. The maxima are in Field maxima above; the Goldbach page fields
(old base, rows, decomposition list) stop at the page count of the last result (see
[core](core.md)), with no maximum before one. A Visualize window opened by Visualize reads its "from" from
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
`test_irreducibility_blocks`, `test_irreducibility_rhythm`, `test_irreducibility_speed` (the
time budget at the layout maxima, results equal to integers and to `digit_step`, the block
lists), `test_research_irreducibility_tab`, `test_field_refusal_app`
(refused fields and minima), `test_research_limits` (ceilings, field maxima, primecount batches),
`test_research_limits_app` (Settings > Limits, maxima in the tabs, formulas),
`test_research_formula`.



## Known gaps

- None in Irreducibility: at the layout maxima every computation stays within about 1.5 s.
