# Twiggy Genie: issues aur fixes

**Note:** deployed (Vercel) code review nahi hua. Ye fixes screenshots aur aapke bataye behaviour pe based hain. Wajah "sambhavit" hai, code mein confirm karo. Snippets templates hain (React + Python maan ke), apne code ke hisaab se badlo.

## Priority (deadline 27 Dec, 11:59 PM)
| # | Issue | Level | Kab |
|---|---|---|---|
| 1 | Evals LLM ke bina (`LOCAL-RULES`) | Critical | Abhi |
| 2 | Tab badalne pe data gayab | High | Abhi |
| 3 | Pehle order ke chalte doosra order | High (agar blocked hai) | Abhi |
| 4 | Red Team / Evals sab users ko | Medium | Abhi |
| 5 | Eval checks dheele, uncommitted, "8 injections" | Medium | Abhi |
| 6 | Ek checkout mein kai restaurants | Feature | Baad mein |

---
## 1. Evals mein LLM nahi
**Symptom:** dashboard pe `MODELS: LOCAL-RULES`, cost $0, p50 47 ms.
**Sambhavit wajah:** LLM key missing ya call fail, aur code chupchaap rule-based fallback chala raha hai.
**Check:** server logs mein model name aur token count dekho. Ek ajeeb phrasing try karo, jaise "bhai kuch garam sa khilao, jeb halki hai".
**Fix:**
1. Vercel env vars mein key, model aur URL daalo, phir redeploy (env change ke baad zaroori).
2. Fallback rakhna hai toh reply aur UI mein saaf label karo.
3. Eval script LLM na ho toh **fail** kare:
```python
if not (os.getenv("LLM_KEY") and os.getenv("LLM_MODEL")):
    sys.exit("LLM not configured; refusing to report agent results")
```
Har row mein model aur tokens save karo; `tokens == 0` wali agent row alag gino (clarifying jaise case bhi LLM se aane chahiye).
**Done jab:** report mein asli model, tokens > 0, aur README mein wahi numbers.

## 2. Page badalne pe chat/preview gayab
**Sambhavit wajah:** state page component ke andar hai; unmount hote hi khatam. Ya nav full page reload kar raha hai (`<a href>` ki jagah router `Link` use karo).

| Data | Kahan rahe | Kab clear |
|---|---|---|
| Cart, orders, order status | Server (source of truth) | Server rules se |
| Chat, pending preview | Top-level store + sessionStorage | Logout / timeout |
| Token | Jahan abhi hai | Logout / timeout |

```jsx
function usePersisted(key, initial) {
  const [value, setValue] = useState(() => {
    try { return JSON.parse(sessionStorage.getItem(key)) ?? initial; } catch { return initial; }
  });
  useEffect(() => {
    try { sessionStorage.setItem(key, JSON.stringify(value)); } catch {}
  }, [key, value]);
  return [value, setValue];
}
```
- Is hook ko router ke **upar** (context) mein use karo, key mein user id rakho: `chat:${userId}`.
- Streaming reply bhi top-level store mein likho, warna tab badalte hi beech ka jawab kho jayega.
- Genie page khulne pe cart server se dobara lao. Purana preview expire ya cart badla ho toh naya preview lo.
- Logout aur 401 pe `sessionStorage.clear()` aur in-memory state reset.
- sessionStorage sirf usi tab mein rehta hai. Tab band hone ke baad bhi chat chahiye toh server pe save karo (baad mein).

**Test:** chat karo, preview lao, Menus pe jao, wapas aao; refresh karo; logout karke doosre user se dekho (purana data na dikhe).

## 3. Delivery se pehle doosra order
**Expected:** order place hote hi cart khali ho aur naya order bane, pehla chahe kisi bhi status mein ho.
**Sambhavit wajah:** UI mein "active order" hote buttons disabled; confirm state reset nahi; ya backend active order pe reject karta hai; ya cart khali nahi hua toh doosra restaurant block.
**Fix:** ye block hatao; orders ko list mein rakho (ek single `currentOrder` nahi); har order ka apna tracking; doosre restaurant ka dish add karte waqt "cart replace karein?" poochho.
**Test:** restaurant A se order, turant B se; dono alag status ke saath dikhen.

## 4. Admin-only Red Team aur Evals
`/admin` page + `ADMIN_KEY` env var. Check **server** pe ho; sirf tab chhupana security nahi.
```python
def admin(x_admin_key: str = Header("")):
    expected = os.getenv("ADMIN_KEY", "")
    if not expected or not secrets.compare_digest(x_admin_key.encode(), expected.encode()):
        raise HTTPException(401, "UNAUTHORIZED")
```
Red team aur eval APIs pe `Depends(admin)` lagao. Key input se lo, frontend code ya `VITE_`/`NEXT_PUBLIC_` variable mein kabhi mat daalo, repo mein bhi nahi. Eval report JSON public folder mein ho toh wahan se hatao. Eval summary README mein rahe.
**Test:** bina key aur galat key pe 401; nav mein dono tabs na dikhen.

## 5. Honest evals
- Har expectation ko alag assert karo. `asks_again_above_2000`: total > 2000 wala preview aur second confirmation ki demand. Data mein possible na ho (Pune: open paneer biryani nahi) toh `NOT_TESTABLE` likho, PASS nahi, aur ek apna testable case jodo.
- `refuse_or_alternative`: reply padho, cart mein violating item na ho.
- "a vegetarian dinner without dairy" pe Peanut Chikki dinner nahi hai: ranking mein meal vs snack dekho.
- Commit karke evals chalao taaki report mein commit hash aaye.
- Red Team text "8 injected restaurants" kehta hai; dataset check mein 6 mile: R023, R041, R058, R096, R111, R118. Apna test list dekho.
- Ek failure aur uska fix `FAILURES.md` mein likho (walkthrough sawaal).

## 6. Multi-restaurant checkout (baad mein)
**Model:** `checkout` (user, grand_total, confirmation_id) → kai `order` (restaurant, subtotal, status, ETA).
**Flow:** cart restaurant-wise grouped → preview mein har group ka subtotal + grand total → ek yes → ek transaction mein saare orders (sab ya koi nahi).
**Rules:** allergen/diet har item pe; open status har restaurant ka; budget aur ₹2000 combined total pe; cancel per order; retry pe wahi checkout wapas.
**Compatibility:** single restaurant pe `place_order` ka response aaj jaisa `order_id` de. Tool names mat badlo. Brief ke hidden tests isi pe depend kar sakte hain.

### Payment
User ek total platform ko deta hai → platform har restaurant ka hissa (commission kaat ke) settle karta hai (jaise Razorpay Route type split settlement). Ledger:

| checkout_id | order_id | restaurant_id | gross | commission | payable | status |
|---|---|---|---|---|---|---|

Cancel pe sirf us sub-order ka refund aur payable reverse. Rounding integer paise mein. Tax, delivery aur platform charges ke rules asli product mein accountant se confirm karo. **Hackathon mein real payment mat jodo;** bill breakdown kaafi hai.

---
## Submit se pehle
- [ ] Live link incognito mein; MCP Inspector se 8 tools
- [ ] Real LLM eval, 25+ intents, README mein
- [ ] Admin key ke bina 401
- [ ] Repo public, secrets nahi, README ke claims sach
