# Twiggy Genie storefront

## Design and AI usage

On 26 December 2026, Ganesh requested a frontend redesign. ChatGPT assisted with the React views, CSS, logo, dish image mappings and browser checks. The new food images in `public/plates/9.webp` through `45.webp` and `feast.webp` were generated with AI for illustration. They do not establish ingredients or portion size. Some variants share an image. Names, availability, prices, dietary labels and listed allergens still come from the API.

The frontend serves its images and fonts locally. The new Fraunces italic font is distributed through Fontsource under the SIL Open Font License. The existing DM Sans remains the main interface typeface.

## Verification

Build from the frontend folder with `npm ci` and `npm run build`. With Python Playwright and Chromium installed, run these optional checks from the same folder.

```cmd
python tests\genie_ui.py
python tests\storefront_ui.py
```

Both scripts run against the compiled UI with simulated responses. They do not call Groq, verify a real database or place real orders. Set `CHROMIUM_PATH` if the browser executable is outside Playwright's installation. Set `TWIGGY_SHOTS` to an output folder to capture the storefront screens.

Before a demo, sign in against your own server, check your delivery city and diet, compare two dishes in Genie and verify cart quantities. Review a checkout preview and return to the cart without confirming. Open Orders to check the most recent order and the history list.
