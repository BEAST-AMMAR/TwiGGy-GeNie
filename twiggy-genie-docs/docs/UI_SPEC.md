# UI spec
Job: let a person order by talking while always seeing what will be ordered.

## Screens
Sign up / profile; Genie (main); Order tracking (inline + panel); later: Red Team Lab, Eval dashboard, Group order.

## Genie layout
```
desktop                          mobile
| header: city, diet, allergens |  header
| chat + tool trace | cart      |  chat
|                   | receipt   |  sticky cart bar -> sheet
| input, mic        | confirm   |  input
```
## Tokens
- Colour: ink #1C2321, paper #FFFFFF, leaf #1F6F4A (safe/confirm), turmeric #E0A100 (warning), chilli #B3261E (blocked). Define dark values too.
- Type: one family with good Devanagari support (e.g. Mukta) with system fallback.
- The one memorable element is the **Safety Receipt**, styled like a kitchen order slip: allergen, diet, open, budget, ETA, each pass/fail in words, not colour alone.

## Behaviour
- Tool trace in plain words ("Searched Chinese places"), expandable for arguments.
- Button says "Place order, Rs X". Over Rs 2000 a second explicit step.
- Empty, loading, error, rate-limited and server-waking states all have text telling the user what to do.
- Keyboard focus visible, reduced motion respected.
