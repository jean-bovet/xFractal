---
name: release
description: "release", "App Store", "submit xFractal", "ship to the public": publish the xFractal build testers have on TestFlight to the App Store (iOS and Mac, one purchase). A TestFlight build is `/testflight`.
allowed-tools: Read, Edit, Write, Bash, AskUserQuestion
---

# /release — publish the tested TestFlight build of xFractal to the App Store

- App: **xFractal**, bundle ID `ch.arizonasoftware.xfractal` (the 2008 App Store app; the rewrite
  shipped as 2.0 on iOS and the Mac, uploaded from Xcode before this skill, untagged), App Store product `xFractal-iOS` (the Xcode Cloud product, passed
  as `--app xFractal-iOS` to every `app-store` call). The Xcode Cloud product builds both apps.
- Platforms: iPhone and iPad (`xFractal-iOS`, App Store platform `IOS`, families `iphone,ipad`) and
  the Mac (`xFractal-MAS`, platform `MAC_OS`, family `mac`). They share one App Store listing (one
  universal purchase), but App Store Connect keeps **one version per platform**: every `app-store`
  step below runs once for `--platform IOS` and once for `--platform MAC_OS`, and Jean submits each
  platform's version.
- The App Store setup: `RELEASING.md`. The privacy policy is `https://jean-bovet.ch/xfractal/privacy/`; its source is in the website's repository. `docs/privacy.html` (GitHub Pages) is a pointer to it and is never deleted.
- No `release` branch: the `v<version>` tag marks the published commit. The `v1.0` tag is older: it
  marks the Mac DMG published with Sparkle (frozen, see `RELEASING.md`), not an App Store release.

## How a release reaches the App Store

- **This skill builds nothing.** Every build comes from `/testflight`. `/release` publishes the
  commit `origin/testflight` points to — the **candidate**, the build Jean tested — even when `main`
  has moved on since; those later commits wait for the next `/testflight`.
- **Nor does it run tests.** Every test already ran in `/testflight`'s full run, the only run of all
  of them (`/develop` lands each plan on only the tests the change needs). A red test is fixed
  through `/develop`, then another `/testflight`.
- The version was set by `/testflight` and stays the same for every TestFlight build until this
  skill tags it. Fixing a rejected or broken candidate is therefore another `/testflight` at the same
  version, then `/release` again.
- The `app-store` tool creates the App Store version, sets What's New on every locale, configures
  the phased release and attaches the candidate's build (`attach-build`), per the global rules on the
  App Store tools (as does `release-check`, §2b). Submitting for review is Jean's, in App Store Connect.
- Three hard stops: the readiness audit (§2b) when it finds a problem, the notes review (§4) and App
  Review (§6). Never continue past one without an explicit answer from Jean.
- **Retired domains and email addresses** follow the global rules, everywhere: shipped files, every
  App Store URL, description and notes. Both checkers in §2b flag them.
- It runs in the main conversation — no subagent. Stop on the first failure, say which step failed
  and why, and leave the rest undone. Never fake a check that is Jean's to make.

## 1. Guards

```bash
git rev-parse --abbrev-ref HEAD                      # must be main
git status --porcelain --untracked-files=all         # must be empty
git fetch origin main testflight --tags
git rev-list --count main..origin/main               # must be 0 (main not behind)
git rev-parse origin/testflight                      # the candidate
git merge-base --is-ancestor origin/testflight main  # must succeed
```

Changes you did not make: never stash, commit, discard or include them. Name them and ask Jean.

In a repo whose `main` takes pull requests, `origin/testflight` not in `main` usually means the last
`/testflight` pull request is still open: Jean merges it with a merge commit first. (xFractal's `main` takes
direct pushes today.)

## 2. The candidate — new, resumed or nothing

The marketing version is `CFBundleShortVersionString` in both Info plists, which must carry the same
value (`/testflight` keeps `MARKETING_VERSION` in `xFractal.xcodeproj/project.xcproj` equal to it):

```bash
git show <candidate>:xFractal/Info-iOS.plist | grep -A1 CFBundleShortVersionString
git show <candidate>:xFractal/Info-MAS.plist | grep -A1 CFBundleShortVersionString   # must match
```

Read the candidate's version. It must be above the live App Store version, and match the version being
prepared there when one already exists (`app-store status --app xFractal-iOS`, on both platforms); otherwise
stop. Then:

```bash
git rev-parse -q --verify "v<version>^{commit}"       # the version's tag, if any
git describe --tags --abbrev=0 --match 'v*' <candidate>^   # the last release tag before it
git log --format='%h %s' <last-tag>..<candidate>      # what the App Store has not received
```

On a **first release** there is no `v*` tag yet: `describe` fails, and the range is the whole history up to
the candidate (`git log <candidate>`); it is not empty. xFractal is past that: `v1.0` (the Sparkle DMG, see
above) exists and 2.0 is live untagged, so What's New covers the changes since the live version (§4).

- **Tag on the candidate**: this version is already released. Report `app-store status` and stop.
- **Tag on another commit**: the candidate's version has shipped before; `/testflight` must bump
  it first. Stop.
- **No tag, range empty**: nothing to release. Stop.
- **No tag, and `git log --format=%s <candidate>..main` has `Release notes <version>`**: an earlier
  run stopped after §5 (a repo landing through pull requests also matches an open PR of that title:
  `gh pr list --search "Release notes <version>"`). Keep those notes, re-run §6 (`prepare` is idempotent) and continue. A notes
  file without that commit is only a draft: §4 rewrites it from the range. A first release has no
  notes commit: a resumed run simply repeats §2b and §6, both read-only or idempotent.
- Otherwise it is a **new release** of that range.

**CI.** Find the Xcode Cloud run of the candidate's commit (`xcode-cloud builds --limit 10`) and
`report` it: every action passed, including test actions on a run marked SUCCEEDED, and the run has
zero warnings in our own sources (or the warnings policy the repo states in its own part). Note its
build number for §6.

Here: `xcode-cloud builds xFractal-iOS --limit 10` and `xcode-cloud report xFractal-iOS <build number>`
(the tool's path is in the global working agreement). The run that pushing `testflight` started holds
both archives (Archive - iOS, Archive - macOS): both must have passed and uploaded.

**App Store eligible.** `xcode-cloud audience xFractal-iOS` must show `APP_STORE_ELIGIBLE` for both
archive actions of the TestFlight workflow (switched on 2026-10-21; 2.1's build 224 was
`INTERNAL_ONLY`). An `INTERNAL_ONLY` build is TestFlight-only and App Store Connect never attaches it
to a version; the API cannot change the setting. Stop and ask Jean to set each archive action's
Distribution Preparation to "App Store Connect" (Xcode ▸ Integrate ▸ Manage Workflows), then
`xcode-cloud rebuild xFractal-iOS <build>` (the same commit, a new build number: use that one from
here on).

## 2b. Readiness audit (STOP on any problem)

App Review and App Store Connect reject, or hold, a submission for things no test catches. Run both
read-only checkers. `release-check` reads the working tree, which §1 proved is `main`; when
`git diff --stat <candidate> main` touches the project, Info.plist or sources, run it in a
temporary worktree of the candidate instead (`git worktree add`, then remove it).

```bash
release-check                                                        # the repo's sources
app-store check --app xFractal-iOS --platform IOS --version <version> --families iphone,ipad
app-store check --app xFractal-iOS --platform MAC_OS --version <version> --families mac
```

`release-check` reads `project.xcproj`; the families and version it prints may not reflect the
plists (§2 reads the version there). The families above are xFractal's.

Each prints `PROBLEM`, `CHECK` and `ok` lines. What they cover, and what to judge in the `CHECK`s:

| Area | Watch for |
|---|---|
| Privacy manifest | Required-reason APIs (UserDefaults, file timestamps, boot time, disk space, keyboards) used without `PrivacyInfo.xcprivacy` declaring them: ITMS-91053, rejected. An app with extensions declares each one in the manifest of every bundle that compiles it (shared sources count for each); xFractal has no extensions, one `xFractal/PrivacyInfo.xcprivacy` |
| Export compliance | No `ITSAppUsesNonExemptEncryption`: every build waits on "Missing Compliance" |
| Description, keywords, promotional text | Still true of this build: an old description promising removed features (guideline 2.3), a retired domain, an old device ("iPod touch") |
| Screenshots | A set at the required size for **every** device family the build supports, in every store locale (a newly added iPad needs iPad screenshots); old sets that show an outdated UI |
| App Preview videos | The `<locale>: App Preview videos` `CHECK` line lists each locale's videos: do they still show this build's UI? An outdated video is replaced or removed (`app-store previews`), not left; a locale with none is fine unless the repo ships them |
| URLs | Support and marketing URLs on every locale, a privacy policy URL (required), all `https` and returning 200, none on a retired domain |
| Copyright | Current year |
| Age rating | Questions Apple added since the last release left unanswered block submission |
| Email addresses | As the global rules place them: the App Review contact is the `apple-review` address; support pages, description and in-app text use the `public` one; the `never-public` address appears nowhere |
| App Review details | Contact still current; "sign-in required" off unless there is a login; notes that explain every permission (`NS…UsageDescription`) and any hidden or hard-to-reach feature |
| App Privacy label | Not readable through the API: compare it with what the build collects (permissions, SDKs, network use); an app last updated before 2020 may have none |
| Features removed since the live version | What's New (§4) must say so; the description must not still promise them |

Two things the checkers do not read, judged by hand (rules and sizes in `docs/iphone-duo.md`, next to the tools the global working agreement names):

- **iPhone Duo SDK**: the candidate's iOS build was archived with the iOS 27.1 SDK or later (`xcode-cloud report
  <build> --logs DIR`, then grep the iOS archive log for `iPhoneOS27.1.sdk`; "Latest Release" workflows have had it
  since Xcode 27.1). A 27.0 build leaves the inner display's right edge to the status bar: not a stop, but say so in
  the report, and never call such a build Duo-ready.
- **iPhone Duo screenshots**: a set for the inner display (2853 x 2007) and one for the outer display (1398 x 2034)
  when the repo has them (`/app-store-screenshots`); they earn the product-page badge now and are required from
  April 2027 for 27.1-SDK apps. `check` lists them as `IPHONE_DUO: <n> (asset library)`; they are uploaded with
  `app-store screenshots --display-class IPHONE_DUO` (both sets' files in one call per locale, the inner display's
  slides then the outer's: that skill, §4), never by hand.

A first release's page starts empty, so the first audit lists the whole page as problems (copyright,
description, support and privacy URLs, screenshots for every family, the age rating questionnaire, the App
Review contact): all of them are fixed with the page tools below before going on.

If either checker exits non-zero, or a `CHECK` shows something false, **stop**: list each problem
with its proposed fix (code fixes follow the repo's own workflow and need a new `/testflight`;
App Store page fixes use `app-store metadata`, `age-rating`, `screenshots` and `previews`; pages on the web go
on the non-retired domain), and ask Jean whether to fix them. Resume at §2 once fixed — a code fix
changes the candidate.

## 3. Questions

Ask with `AskUserQuestion`, in one call (skip what Jean already answered):

1. **Tested** — is the TestFlight build `<version> (<build>)`, commit `<candidate>`, good to
   publish? Anything but yes: stop.

2. **Screenshots** — §2b proved an iPhone 6.9", an iPad 13" and a Mac set exist; did the UI change
   enough to retake any of them (`/preview-gallery` shows the iPhone screens)?
3. **Description** — does a new feature, or a change on one platform, belong in it?
4. **Privacy policy** — does the range change what the app stores or sends, so the privacy policy
   on jean-bovet.ch and the App Privacy label must change?

## 4. App Store notes (STOP for review)

Read the subjects and bodies of the §2 range. Keep only what a user of the App Store version will
notice, written from their side: no ticket ids, internal names, file names or "fix for #…"; no
emoji (App Store Connect rejects some); at most 4000 characters per locale.

**First release: no What's New.** App Store Connect shows no What's New for an app's first version and
refuses one: skip §4 and §5 (no notes file, no notes commit); the description carries what the app does.
From the second release on, the full flow applies.

Ten notes files, used for both platforms: `ReleaseNotes/<version>-en-US.txt` first, then its
translations `-fr-FR.txt`, `-de-DE.txt`, `-it.txt`, `-es-ES.txt` (also used for es-MX), `-pt-BR.txt`,
`-ja.txt`, `-tr.txt`, `-ar-SA.txt` and `-he.txt` (the app ships in all of them; use the app's own words from
`xFractal/Localizable.xcstrings`; French and German address the user as *vous* / *Sie*, Italian, Spanish
and Portuguese as *tu* / *você*, Turkish as *siz*, Japanese in polite form, Hebrew in gender-neutral forms, Arabic in Modern Standard Arabic with formal address). Plain text: a one-line lead, then short `- ` lines;
match the previous file's tone once there is one (`app-store status` shows the live notes). Say when an
item concerns only iPhone/iPad or only the Mac.

**Every locale of the page.** One notes file per locale the App Store page carries (the eleven of `AGENTS.md`);
no locale falls back to the English notes. The one shared file is es-MX, which uses the `es-ES` notes (both Spanish
pages share the `es` text). Every locale but English is written, not machine-literal: the app's own strings where it
speaks that language, the page's description elsewhere. Locales Jean doesn't read get translation checks (Apple's
glossary, a blind back-translation).

The rewrite already shipped as 2.0, so What's New describes the changes since the live version;
`app-store status` shows its notes. The first release with the translated app (2.1) says so first:
the app is now available in French, German, Italian, Spanish, Portuguese, Japanese and Turkish. The first release with
Hebrew and Arabic (2.3) says so first: the app is now also available in Hebrew and Arabic.

**The App Store page.** Every language's description lives in `AppStore/`, one per platform
(`description-ios-<locale>.txt`, `description-mac-<locale>.txt`, at most 4000 characters), the
keywords in `AppStore/keywords.txt` (at most 100 bytes per locale), the name and subtitle in
`AppStore/app-info.txt` (at most 30 characters each). When the range changes what a description
promises, update the English one and its translations, show them with the notes, stage them with the notes
commit (§5) and push them with `app-store metadata` in §6 — only when `AppStore/` changed, or `check`
reports a locale missing something. Refuse any page file that still contains `TODO`. 2.0 was
en-US only: 2.1 adds `fr-FR`, `de-DE`, `it`, `es-ES`, `es-MX`, `pt-BR`, `ja` and `tr` to the listing (§6); 2.3 adds `ar-SA` and `he`.

Show Jean every notes file in full, with the commit list it came from, and ask for a yes or his
edits. Apply edits and show again until approved. **Do not commit before that.**

## 5. Commit the notes on `main`

Stage only the notes files (and `AppStore/` when it changed) — never `git add -A` — and end the commit message with the session's
attribution trailer:

```bash
git commit -m "Release notes <version>"
git push origin main
```

A repo whose `main` takes pull requests commits on a `release-notes-<version>` branch instead, pushes
it and opens a PR titled `Release notes <version>` (the subject §2 looks for); Jean merges it, never
push `main`. §6 does not wait for the merge: `prepare` reads the local file. (xFractal's `main` takes
direct pushes today.)

The notes commit lands after the candidate on `main`; the tag in §7 still goes on the candidate.

## 6. App Store Connect (STOP for App Review)

For each platform, `<P>` = `IOS` with `<p>` = `ios`, then `<P>` = `MAC_OS` with `<p>` = `mac`
(`N=ReleaseNotes/<version>`):

```bash
app-store status --app xFractal-iOS
app-store prepare --app xFractal-iOS --platform <P> --version <version> --notes-file $N-en-US.txt \
    --notes fr-FR=$N-fr-FR.txt --notes de-DE=$N-de-DE.txt --notes it=$N-it.txt \
    --notes es-ES=$N-es-ES.txt --notes es-MX=$N-es-ES.txt --notes pt-BR=$N-pt-BR.txt --notes ja=$N-ja.txt --notes tr=$N-tr.txt \
    --notes ar-SA=$N-ar-SA.txt --notes he=$N-he.txt
app-store metadata --app xFractal-iOS --platform <P> --version <version> \
    --add-locale fr-FR --add-locale de-DE --add-locale it \
    --add-locale es-ES --add-locale es-MX --add-locale pt-BR --add-locale ja --add-locale tr --add-locale ar-SA --add-locale he \
    --name "<locale>=xFractal" … --subtitle "<locale>=…" … \
    --description en-US=AppStore/description-<p>-en-US.txt --description fr-FR=AppStore/description-<p>-fr-FR.txt \
    --description de-DE=AppStore/description-<p>-de-DE.txt --description it=AppStore/description-<p>-it.txt \
    --description es-ES=AppStore/description-<p>-es-ES.txt --description es-MX=AppStore/description-<p>-es-MX.txt \
    --description pt-BR=AppStore/description-<p>-pt-BR.txt --description ja=AppStore/description-<p>-ja.txt \
    --description tr=AppStore/description-<p>-tr.txt --description ar-SA=AppStore/description-<p>-ar-SA.txt \
    --description he=AppStore/description-<p>-he.txt \
    --keywords "<locale>=…" … \
    --support-url https://github.com/jean-bovet/xFractal --marketing-url https://github.com/jean-bovet/xFractal \
    --privacy-url https://jean-bovet.ch/xfractal/privacy/ \
    --review-contact-email <apple-review address>   # from the global working agreement's contacts
app-store prepare …                      # the same prepare again, only when the first one created the version: gives the added locales their What's New
app-store age-rating --app xFractal-iOS --set socialMediaAgeRestricted=false   # once (the app info is shared); 2.0 left it unanswered
app-store attach-build --app xFractal-iOS --platform IOS --version <version> --build <build>     # the candidate's, from §2
app-store attach-build --app xFractal-iOS --platform MAC_OS --version <version> --build <build>  # one run holds both platforms' builds
app-store check --app xFractal-iOS --platform IOS --version <version> --families iphone,ipad     # must report 0 problems and "build <build> attached"
app-store check --app xFractal-iOS --platform MAC_OS --version <version> --families mac         # must report 0 problems and "build <build> attached"
```

`attach-build` refuses a build that is missing, still processing, expired or internal-only; wait
for processing, or see "App Store eligible" in §2.

`prepare --release-type` sets the type only when it creates the version; one that already existed keeps
its type (`app-store status` prints `releaseType=`), and no subcommand changes it: a wrong type is
Jean's manual step in App Store Connect (App Store Version Release), listed below and verified with
`status` before the §8 report. **On a first release skip `prepare`**: the version
already exists, and `prepare` would set a What's New a first version cannot carry; fill the page with
`app-store metadata`, `age-rating` and `screenshots` instead, then `attach-build` and `check`. A first
version has no phased release.

**A new page locale** is added with `app-store metadata --add-locale <l> --name <l>=xFractal` (each new
locale needs its name, as in the `metadata` call above). Run that `metadata` call **before** `prepare` whenever the
version already exists (`app-store status` lists it: a resumed release, a first release), so one pass gives the new
locale its What's New. `metadata` refuses a version that does not exist yet, so when `prepare` creates the version
the order is the block's: `prepare`, `metadata`, then `prepare` again.

**Known URLs.** The support and privacy URLs are recorded above: when `check` finds one missing, set it
with `app-store metadata --app xFractal-iOS --platform <P> --version <version> --support-url … --privacy-url …`
(a bare URL serves every locale; `<l>=URL` sets one) without asking Jean.

**Screenshots: you upload them, Jean only approves.** When §3 or §2b says screenshots need updating, or `check`
lists a device family with no set (an `IPHONE_DUO` set missing counts), render every set, show Jean all the renders
in one go, and once he approves, upload them yourself with `app-store screenshots --app xFractal-iOS`
(`--platform IOS`: `APP_IPHONE_67`, `APP_IPAD_PRO_3GEN_129`; `--platform MAC_OS`: `APP_DESKTOP`; the Duo sets as §2b
says), for every locale the page carries: none falls back to the English set (es-MX shares the `es` captures). Jean
never uploads by hand. Run `check` again afterwards, until every family has its set.

`metadata` gets the keywords from `AppStore/keywords.txt` (one `--keywords` per line) and the names
and subtitles from `AppStore/app-info.txt` (one `--name` and one `--subtitle` per line). `--add-locale` does nothing for a
locale the version already has, so the same commands serve every release; `metadata` only matters
when `AppStore/` changed or `check` reports a locale missing something. Each added locale then gets
its own screenshots (`/app-store-screenshots`: the headlines in that language, the app in its own
language where the app has it).

The product page header and search results images (`/app-store-screenshots`, `AppStore/header.json` and
`AppStore/search-results.json`) are uploaded here, once Jean approved the renders and only when they changed:
`app-store creative --app xFractal-iOS --placement header --version <version> FILE`, then `--placement search` with
the other file. Both are text-less, so one upload each serves every locale (a localized image would take one call
per locale with `--locale <l>`).

When the app ships on several platforms, each has its own version of the same number. If App Store
Connect refuses a step for one platform (What's New, the phased release), stop and report the error to
Jean.

Then list Jean's manual steps:

- confirm the App Privacy label matches the build (the API cannot read it);
- submit version `<version>` for review, each platform separately (the `IOS` and the `MAC_OS`
  version);
- switch the release type when `app-store status` shows the wrong `releaseType=` (above);
- the privacy policy changed (§3 answer 4): edited in the website's repository and deployed there, and the App
  Privacy label in App Store Connect.

**Stop here** until Jean says App Review approved the version (or he released it). On a rejection
that needs a code change: land the fix, `/testflight` (same version), then `/release` again.

## 7. Ship: tag the candidate

The tag is lightweight and goes on the **candidate**, not on `HEAD`:

```bash
git tag v<version> <candidate>                    # only when §2 found no tag
git push origin v<version>
git ls-remote origin "refs/tags/v<version>"       # must print the candidate's SHA
```

When the app ships on several platforms, tag only once every platform's version is approved: the tag
says the candidate shipped everywhere. Here: once **both** the `IOS` and the `MAC_OS` version are approved
or released; if Jean releases one platform first, the tag waits for the other.

No release branch.

## 8. Report

- the version, the candidate's sha and build number, the range that shipped, the tag;
- the notes commit (none on a first release);
- the manual steps still open in App Store Connect, if any;
- that the next `/testflight` bumps the version.
