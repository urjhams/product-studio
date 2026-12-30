# UI proof

Spec P1-21. Failure it answers: the taste lens passing a screen it never saw. An Apple app is proved on the simulator, which needs a Mac or a macOS CI runner (Xcode Cloud, a GitHub macOS runner); a web app in a browser, on any machine (below). The bundle starts neither: its tests use fixture files.

## What a proof is

- A screenshot or a short recording under `docs/agent/proof/<BH-id>/`, committed in the same range as the UI change.
- The test that produced it, named in the pull request body ("UI proof" section) or in the commit message.
- Needed for a `BH-` id on a UI flow when `profile.review.ui_proof` is `on`, or `hero` and the behavior is marked `- Hero: yes` in BEHAVIORS.md. BH-001 is hero by rule: `- Hero: no` on it is a doubt, and `land.py commit` refuses a UI change.

## Run it through the wrapper

`python3 scripts/studio/studio.py heavy -- <command>` for every Playwright and XCUITest run. It waits for its turn on this machine, has a time limit (`--timeout`, an hour when not given), and ends the browser, the server and the node or test process it started, also after a failure or a timeout. Failure it answers: headless Chrome left on for hours, because a helper ended it only at the test's last line. Name the simulator by its id (`-destination 'id=<UDID>'`): the wrapper shuts down that one if the run turned it on, and leaves one that was on before. A container ends with the run when it carries `--label studio.run=$STUDIO_RUN`.

A computer-use run is no command, so the agent ends what it turned on itself: `xcrun simctl shutdown <UDID>`, one device, never `all`.

## Apple app: XCUITest attachment pattern

Tag the test with the id, drive the flow, attach the screenshot, keep it:

```swift
// BH-012
func testBH012EmptyState() throws {
    let app = XCUIApplication()
    app.launch()
    // ... drive the flow to the state BH-012 describes ...
    let shot = XCTAttachment(screenshot: app.screenshot())
    shot.name = "BH-012"
    shot.lifetime = .keepAlways
    add(shot)
}
```

Run it with `python3 scripts/studio/studio.py heavy -- xcodebuild test -destination 'id=<UDID>' -resultBundlePath Proof.xcresult`, export the attachment (`xcrun xcresulttool export attachments --path Proof.xcresult --output-path docs/agent/proof/BH-012`), and commit the file. A short recording works the same way with `xcrun simctl io booted recordVideo`.

## Web app: Playwright pattern

For a project that has `@playwright/test`. Adding it is a new dependency, so it lands as one. Tag the test with the id, drive the flow, and write the screenshot straight into the proof folder:

```ts
import { expect, test } from '@playwright/test';

// BH-012
test('BH-012 empty state', async ({ page }) => {
  await page.goto('/');
  // ... drive the flow to the state BH-012 describes ...
  await expect(page.getByText('No routes yet')).toBeVisible(); // wait for the state, never for a time
  await page.screenshot({ path: 'docs/agent/proof/BH-012/empty.png', fullPage: true });
});
```

Run it with `python3 scripts/studio/studio.py heavy -- npx --no-install playwright test`, and let `webServer` in `playwright.config.ts` start the app. Commit the file. A layout that changes on a phone needs a second shot at that width (`page.setViewportSize`). Use test data only: the screenshot is committed, so no real person's data and no key may be on the page.

## BH-001, the first value

The BH-001 proof test measures N, the number in lock.md, `- First value within`. Install the app fresh (delete it from the simulator first, so there is no saved state), launch it, and wait for the element that shows the first value with `waitForExistence(timeout: N)`. The test fails when the call returns false, then attaches the screenshot as above.

```swift
// BH-001
func testBH001FirstValue() throws {
    let app = XCUIApplication()
    app.launch()  // after a fresh install
    let firstValue = app.otherElements["first-value"]
    XCTAssertTrue(firstValue.waitForExistence(timeout: 5))  // 5 is N from lock.md
    // ... attach the screenshot as in the pattern above ...
}
```

On the web every Playwright test starts with no saved state. Measure from before the page opens:

```ts
// BH-001
test('BH-001 first value', async ({ page }) => {
  const start = Date.now();
  await page.goto('/', { waitUntil: 'commit' });
  await expect(page.getByTestId('first-value')).toBeVisible({ timeout: 5000 });
  expect(Date.now() - start).toBeLessThan(5000); // 5000 is N from lock.md, in milliseconds
  // ... take the screenshot as in the pattern above ...
});
```

## Fallback

When XCUITest cannot reach the flow (a system sheet, another app), a computer-use run drives the simulator and saves the screenshot to the same folder. For a web project without Playwright, a browser tool of the session does the same. Name the run in the "UI proof" section where a test would go.

## Judging

The taste lens opens each proof file. It fails a flow it can only judge from a description.
