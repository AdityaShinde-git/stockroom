# The Missing One

## Stockroom brand film

**Runtime:** 60 seconds  
**Format:** Live-action shop footage intercut with real Stockroom screen recordings  
**Logline:** Before opening, a shop owner finds one fewer ceramic pour-over on the shelf than the inventory says. Stockroom takes the team from physical count to a recorded correction, a supplier order, and a shelf ready for the day.  
**Audience promise:** Know what is on hand, what changed, and what to do next.  
**Tone:** Tactile, human, precise, quietly tense; confidence comes from seeing the work happen, not from claims or interface graphics.

## Screenplay

| Time | Picture and direction | Stockroom footage | Voiceover / dialogue | Sound |
|---|---|---|---|---|
| 00:00–00:06 | Black. A ceramic piece touches an empty shelf with a small, sharp clink. Dawn light crosses the glaze. A hand reaches for the next piece, then stops. Hold on the gap. | None. Let the physical product and the missing space open the story. | **VO:** “Before the door opens, the shelf has a story.” | Room tone, key in the door, ceramic clink. No music for the first two seconds. |
| 00:06–00:14 | One continuous move from the three remaining pour-overs to the shop’s back counter. The owner checks the shelf, then the laptop. The tension is small but immediate: one item is missing from the count. | Real Overview page, framed full-screen. Show the staged row: **Ceramic pour-over · BREW-001 · On hand 4 · Reorder at 6** in “Stock to replenish.” No invented charts or floating UI. | **VO:** “The record says four. The shelf says three. And the shop opens in an hour.” | A restrained pulse begins under real room sound. |
| 00:14–00:25 | Match cut from the product barcode to the cursor entering the same SKU. Cut back to the owner counting each piece by hand. Keep the product visible between screen actions so the interface never becomes an abstract montage. | Real Stock counts flow: start a count, enter/scan **BREW-001**, record **3** against expected **4**, save the **−1** variance. Show the other demo items counted before submitting the session. | **VO:** “Count what’s there. See the difference before it becomes somebody else’s guess.” | Three quiet count taps; one scanner chirp on the match cut. |
| 00:25–00:35 | Close on the owner reviewing the number. No celebratory animation. They make the correction deliberately, then return to the shelf. | Show the real **Adjust stock** form: remove **1**, reason **Cycle count**, save. Cut to the real Stock history row showing **−1 / Cycle count / actor / date**. | **VO:** “Correct the record. Keep the reason with it.” | A soft confirmation sound; music resolves one note, not a triumph sting. |
| 00:35–00:48 | The owner turns to the supplier order already needed for the low shelf. Cut between selecting the item, a printer feeding the order, and the supplier opening the PDF. Later, a delivery arrives at the back door. | Real Purchase order builder: select the staged supplier, add **12** pour-overs, create the PO, download its actual PDF. On delivery, use the app’s **Receive** action for the remaining order quantity. The real product quantity moves from **3** to **15**. | **VO:** “Then the next order starts with a number the team can stand behind.” | Printer feed becomes the roller door. Keep transitions motivated by sound. |
| 00:48–00:56 | The owner shelves the new stock. Morning light fills the shop. The first customer enters; the owner serves them without looking back at the shelf. | Brief real Overview insert: **15 on hand**, above the **6** reorder point. Show no fictional automation or forecast. | **VO:** “From the first count to the next delivery, everyone can see what changed.” | Door bell, cup set down, music opens warmly. |
| 00:56–01:00 | Close on the ceramic pour-over in use. Cut to the Stockroom wordmark on a quiet, clean end frame. | Wordmark and one call to action only. | **VO:** “Stockroom. Know what’s on the shelf. Know what changed.” | Let the final room tone breathe. |

## Product truth: what the film may show

These are real product flows present in the application:

1. **Stock to replenish** lists products at or below their reorder point.
2. **Stock counts** snapshot expected quantities; a user records physical counts, sees variances, and submits the completed session.
3. **Adjust stock** is a separate action. The user chooses a direction and quantity and must provide a reason.
4. **Stock history** records quantity changes with reason, actor, and date.
5. **Purchase orders** can be created for a supplier, downloaded as a supplier-ready PDF, and received into inventory.

Do not imply that submitting a stock count automatically changes inventory, that Stockroom automatically creates or sends purchase orders, or that it predicts demand. The count submission and manual adjustment are distinct steps in the current product.

## Demo workspace for filming

Use an isolated demo workspace, never customer or production data. Clearly treat every name and number below as staged demonstration data:

- Product: **Ceramic pour-over**
- SKU: **BREW-001**
- Starting on hand: **4**
- Reorder point: **6**
- Physical count: **3**
- Adjustment: **−1**, reason **Cycle count**
- Supplier: a real or approved demo supplier in the workspace
- Purchase order: **12** units
- After receiving all 12: **15** on hand

The stock-count session snapshots every active product in its warehouse. Count every demo item before submitting; the hero product is the only item with a variance. Verify each screen and quantity in the running build before filming.

## Capture and edit brief

- **Use actual material:** shoot a real shop, a real ceramic pour-over, real hands counting stock, a real delivery, and direct screen recordings of the working Stockroom application. No generated warehouse, fake dashboard, fabricated customer logo, or composited product-card UI.
- **Visual hook:** the missing place on the shelf. Return to it at each transition; the empty space becomes the story’s visual thread.
- **Camera grammar:** patient macro opening; one motivated move into the workspace; precise match cuts from barcode to screen and printer to delivery; restrained handheld movement only when the count is uncertain; locked-off framing when the record is corrected.
- **Material detail:** capture the clay body, glaze, paper packing, barcode label, and the contrast between a hand-counted object and a clean numeric record.
- **Screen capture:** use the real app at native resolution, hide browser chrome, keep the same SKU visible across Overview, Stock counts, Adjust stock, Stock history, and Purchasing. Record cursor interactions cleanly; do not redraw or animate the interface.
- **Edit and sound:** 24 fps master, 16:9, natural shop sound as the rhythm track, restrained original score, no generic “tech” swooshes. Deliver a 60-second master plus shorter cutdowns and vertical reframes from the same shoot.
- **Brand integration:** Stockroom appears first as the actual working tool, then as the final wordmark. Keep the product’s value in the story, not in a feature-list voiceover.

## Web version

The landing page is a chaptered web adaptation, not the finished 60-second master. It builds from the product record to a physical count, a separate reasoned adjustment, a supplier order, and the final on-hand balance. It uses ordinary document flow—not a pinned/sticky scene, fake 3D warehouse, or scroll-scrubbed interface mockup. Footage is muted, plays only near the visible scene, and pauses off-screen; reduced-motion preferences use still posters. The footer has a direct link to the app and a small ledger-note disclosure.

### Web footage and screen captures

- `stockroom/static/media/pottery-wheel.mp4` — Mixkit pottery-wheel / ceramic-making footage.
- `stockroom/static/media/inventory-check.mp4` — Mixkit warehouse inventory-check footage.
- `stockroom/static/media/cafe-opening.mp4` — Mixkit espresso-machine / cafe footage.
- The three clips were checked against the Mixkit Free Stock Video License: <https://mixkit.co/license/#videoFree>. A separate Mixkit clip marked Restricted was not downloaded or used.
- The product images in the page are real Stockroom screens captured from an isolated, temporary demo workspace. All names, quantities, supplier details, and activity are staged. Images are cropped from those captures for the web layout; no dashboard was composited or redrawn.
- The web version uses licensed stock footage as illustrative B-roll. It is not filmed at a Stockroom customer site and does not claim to show the actual demo shop or supplier.

To produce the full brand film, use the screenplay above as a shoot/edit brief and replace illustrative B-roll with approved location footage, original sound, and recorded voiceover. Keep the product screens real and verify their demo data immediately before capture.
