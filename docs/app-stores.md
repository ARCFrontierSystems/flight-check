# App store readiness

Flight Check can check a mobile app against the parts of the Apple App Store and Google Play rules that show up in code. It is a pre-submission checklist built from evidence, not a store review: findings are things to check before you submit, and the store decides under its rules at the time. Flight Check never says an app will be approved.

## Which projects get store checks

Store checks run only for the stores a project builds an app for:

| Project | Apple App Store | Google Play |
|---|---|---|
| iOS app (Xcode project, `Info.plist`, `ios/` app folder) | checked | not checked |
| Android app (`AndroidManifest.xml`, Gradle `com.android.application`, `android/` app folder) | not checked | checked |
| Cross-platform app (Flutter, React Native, Expo, Capacitor) with both platforms | checked | checked |
| Website, web app, progressive web app, backend, library, command-line tool | not checked | not checked |

The same rule covers three more stores: **Chrome Web Store** (a browser extension: `manifest.json` with extension keys), **Microsoft Store** (a Windows package: `Package.appxmanifest`, a `.wapproj` project, or an `appx`/`msix` build target), and **Steam** (a game with `steam_appid.txt`, the Steamworks SDK or a binding, or SteamPipe build scripts). A project is checked only for the stores it builds for.

The inventory agent must cite the build file that shows the platform. "Unknown" counts as not applicable for store domains, and Flight Check enforces this itself when it assembles results: any store finding for a store the project does not target is set aside as "platform not targeted", and that store's controls are reported as not applicable. Mentions of a store in documentation or plans do not count.

If the app for a store is built from somewhere Flight Check cannot see, declare the domain applicable: ask `/flight-check:status`, or run `applicability override --domain google-play --classification applicable --reason "..."`.

## What is checked

Apple App Store (`app-store-apple`): in-app account deletion, in-app privacy policy link, permission purpose strings, privacy manifest (`PrivacyInfo.xcprivacy`), a privacy-focused login option next to social login, in-app purchase for digital goods, App Tracking Transparency before tracking, and user-generated content moderation.

Google Play (`google-play`): target API level, account deletion in the app and through a web link, in-app privacy policy link, runtime permissions and prominent disclosure, Play Billing for digital goods, and user-generated content moderation.

Chrome Web Store (`chrome-web-store`): Manifest V3, self-contained code with no remotely hosted logic, the narrowest permissions, and a privacy policy when the extension handles user data.

Microsoft Store (`microsoft-store`): a privacy policy when the product handles personal information (Policy 10.5.1), capabilities that match the product (10.6), the Microsoft Store purchase API for games and Xbox products that sell digital goods (10.8.1), and disclosure and safeguards for live generative AI content (11.16).

Steam (`steam`): in-game purchases through the Steam microtransaction API, and guardrails for AI content generated while the game runs.

None of these controls is release-critical: a store gap makes the decision NOT READY only when it is also a security or privacy problem. Store console settings (App Store Connect, Play Console, the Data safety form, review notes, demo accounts) are outside the repository and reported as unverified areas.

## Keeping the rules current

Store rules change. Flight Check handles that in four ways:

1. **Only stable rules.** The checks cover long-standing, code-observable requirements, not wording that changes every few months.
2. **A reviewed date.** `plugins/flight-check/references/store-guidelines.json` records the sources and the date the rules were last compared with the stores' pages. Reports and the readiness summary show that date, and an audit warns when it is more than 90 days old. Updating Flight Check brings newer rules.
3. **A weekly watch (maintainers).** A workflow in Flight Check's own repository compares the store pages with recorded signals every week and opens an issue when one changes, so maintainers review the rules and publish an update. The plugin itself never fetches anything.
4. **Your current rules.** Pass the store's current requirements in the audit context file; they take precedence over Flight Check's summary where they differ:

   ```
   /flight-check:audit --context store-rules.md
   ```

## Limits

Flight Check reads the source; it does not build the app, inspect a compiled binary, or see permissions merged in from dependencies at build time. It does not cover Apple and Google rules that need a running app or human judgement (design, content, spam, metadata, business model), and it is not legal advice.
