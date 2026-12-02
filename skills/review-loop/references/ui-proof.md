# UI proof on the simulator

Spec P1-21. Failure it answers: the taste lens passing a screen it never saw. It runs on a Mac or a macOS CI runner (Xcode Cloud, a GitHub macOS runner), because the simulator needs macOS. The bundle starts no simulator: its tests use fixture files.

## What a proof is

- A screenshot or a short recording under `docs/agent/proof/<BH-id>/`, committed in the same range as the UI change.
- The test that produced it, named in the pull request body ("UI proof" section) or in the commit message.
- Needed for a `BH-` id on a UI flow when `profile.review.ui_proof` is `on`, or `hero` and the behavior is marked `- Hero: yes` in BEHAVIORS.md. BH-001 is hero by rule: `- Hero: no` on it is a doubt, and `land.py commit` refuses a UI change.

## XCUITest attachment pattern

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

Run it with `xcodebuild test -resultBundlePath Proof.xcresult`, export the attachment (`xcrun xcresulttool export attachments --path Proof.xcresult --output-path docs/agent/proof/BH-012`), and commit the file. A short recording works the same way with `xcrun simctl io booted recordVideo`.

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

## Fallback

When XCUITest cannot reach the flow (a system sheet, another app), a computer-use run drives the simulator and saves the screenshot to the same folder. Name the run in the "UI proof" section where a test would go.

## Judging

The taste lens opens each proof file. It fails a flow it can only judge from a description.
