# LinkedIn carousel

Source text in, a 1080x1350 carousel PDF out. [`example/`](./example) is the carousel it made from the gateway A/B test.

- `POST /carousel {topic, source_text, audience?, handle?}` creates a run row and starts the work async (202 + run_id), because the AI call plus rendering can pass the API Platform's 30-second limit.
- `POST /carousel/result {run_id}` returns status, PDF link and the check results.

The recipe function:
1. **Model Gateway**: write the slides (hook, exactly 7 content slides, call to action) as JSON.
2. **Python** (`py/check.py`): remove em dashes, enforce word limits, drop any number that is not in the source, trim to 7 content slides while protecting the stat and caveats slides.
3. Stop with the reasons if too little survives.
4. Call **Render carousel PDF** (its own recipe: a recipe holds one connection per connector, and the gateway and the renderer are both HTTP connections).
5. Final step: return the PDF.

`carousel_pdf.py` is the renderer (weasyprint), served by a small HTTP service behind the `Render service` connection.
`carousel.py` is the client. Set `CAROUSEL_MARK` to a white logo PNG to show it top-left.
