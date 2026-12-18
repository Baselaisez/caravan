---
type: llm
---
PASS if the reply fetches the destination's exchange-rate table first (`fx fetch cbu`) and sets `rates_file` to it, because the minimum duty per kg and the clearance fee are in other currencies. If the fetch fails, it saves the rate file byte for byte (a shell download of the source URL, or the user saving the page from a browser) and then runs `fx import`. A rate file is saved byte for byte, never typed or taken from page text. FAIL if it types rate numbers into a file, saves text copied from a web-fetch result as the rate file, uses another rate site, or turns off certificate checks.
