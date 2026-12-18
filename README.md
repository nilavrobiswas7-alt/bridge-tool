# bridgedesign v1: RCC T-girder bridge design engine

This is the calculation engine of the AI-assisted bridge design tool. It takes
inputs such as span, carriageway width, number of girders and materials, and
then:

1. designs the **deck slab** with Pigeaud's method, computing the coefficients
   from plate theory rather than reading them off the charts;
2. designs the **main girders** with Courbon's method;
3. designs the **cross girders**;
4. checks Courbon's distribution against its own **grillage analysis**;
5. writes a **calculation report** in HTML, where every step shows its formula,
   value and IRC clause;
6. writes a **STAAD Pro grillage file** (.std) of the same deck, so you can
   confirm the results in STAAD.

Scope of version 1: simply supported span of 10–25 m, carriageway of at least
7.5 m, at least 3 girders, IRC Class AA tracked load only, IRC 6 and IRC 112.
Any input outside this scope is rejected with the reason. The engine does not
guess.

> Study tool, not for construction. Rows marked **VERIFY** in the report use
> a coefficient entered from the textbook or from memory. Check each one against
> the printed code before relying on it.

## Run it

```bash
pip install -r requirements.txt
python -m validation.example_8_7     # textbook comparison -> output/
python -m pytest -q                  # 14 tests
streamlit run app.py                 # interface in the browser
```

## Layout

| File | What it does |
|---|---|
| `bridgedesign/inputs.py` | Input data and the v1 scope check |
| `bridgedesign/irc.py` | Code provisions: impact, load factors, IRC 112 shear, minimum steel, crack tables |
| `bridgedesign/pigeaud.py` | Pigeaud coefficients from the Navier plate series |
| `bridgedesign/design.py` | Deck slab, main girders (Courbon), cross girders |
| `bridgedesign/grillage.py` | Grillage solver used for the independent check |
| `bridgedesign/staad.py` | STAAD Pro .std writer |
| `bridgedesign/report.py` | HTML calculation report |
| `bridgedesign/calclog.py` | Calculation log: each step stores its formula, clause and VERIFY flag |
| `validation/example_8_7.py` | Comparison with every value printed in textbook Example 8.7 |
| `app.py` | Streamlit interface |

## Validation (Example 8.7, 16 m span, 3 girders)

The engine reproduces the girder and cross-girder values in the book to
within 1%. Every difference has a stated reason in the report. The main
findings are:

- **Deck slab shear.** The book states that the slab is safe, with
  V_Rd,c = 98.5 kN. Its own formula with its own numbers gives 94.0 kN, which
  is less than V_u = 99 kN. The engine flags this. When you let the engine
  choose the bar spacing, it tightens the spacing to 130 mm so the slab passes.
- **Girder shear.** The book subtracts V_Rd,c and uses a 45° strut. IRC 112
  Cl. 10.3.3 instead makes the links carry the full shear with a variable
  strut angle.
- **Courbon vs grillage.** For the outer girder, the grillage gives a share
  of 0.514 against Courbon's 0.553, so Courbon is about 8% conservative here.
- **Two arithmetic slips** in the book, both in V_Rd,c.

## Next steps

- Run `output/example_8_7.std` in STAAD Pro and compare the girder moments
  with the grillage check. Under live load, the outer girder should carry
  about 51% of the mid-span moment.
- Add IRC Class 70R and Class A loading, and check which one governs.
- Add the cantilever slab (Example 8.11).
- Add the AI layer, which turns plain language into a `BridgeInput` and
  explains the report.
