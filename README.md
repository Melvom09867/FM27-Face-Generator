# FM27 Face Generator

🇩🇪 *Deutsche Anleitung: [LIESMICH.md](LIESMICH.md)*

## ⚠️ Windows warns on download and start – that's normal

The installer isn't paid-signed (yet), so Windows doesn't know it.

- **In the browser:** click "…" next to the file → **"Keep"** (Chrome: **"Download anyway"**) → **"Show more"** →
  **"Keep anyway"**
- **When starting:** **"More info"** → **"Run anyway"**

The EXE is built automatically and publicly traceable from this source code.

Creates **realistic player faces for Football Manager 27** in the right format
(**250 × 250 px, PNG**) – e.g. for your new youth intake. You then simply drag the images onto
the player in the game with the **FaceDrop** mod.

**Features at a glance**

- **Country of birth** (all 211 FIFA countries) and **ethnicity** – automatically matched to the country or set manually
- **Dual heritage**, e.g. "born in Germany, parents from Ghana" or "one parent from Morocco"
- **Age** (also as a range), **gender**, hair colour, hairstyle, facial hair, expression, clothing/colour, background
- **Import the player list from FM** – a matching image for every youth player, named after the player
- **Personality** from FM (e.g. Mercenary → neck tattoo & gold chain, Model Professional → well-groomed & focused)
- **Ageing set** – the same face at 16, 20, 25, 30 … years
- **Free choice of save location**, including automatic detection of your FM folder
- **FM cut-out style** like real facepacks: the head fills the image, background **cut out to transparent** by AI
- Gallery with "Re-roll", "Delete", "Show in folder"; log file `generiert.csv`
- **Reload previously created images** – e.g. to create an ageing set years later
- **20 languages** – every FM27 language (except Arabic); all translations except German are AI-generated

---

## Installation (step by step)

You need **Windows 10 or 11** and an **internet connection**. You do **not** need to install Python or anything
else – the installer takes care of it.

### 1. Download the installer

On this project's GitHub page click **Releases** on the right and download **`FM27-Setup.exe`** from the latest
release. Please do **not** download `FM27-FaceGenerator-win.zip` – the generator uses it automatically for its update.

### 2. Run the installer

1. **Double-click** `FM27-Setup.exe`.
2. If **"Windows protected your PC"** (SmartScreen) appears: **"More info"** → **"Run anyway"**. This happens because
   the program isn't paid-signed. The EXE is built automatically and publicly traceable from this source code.
3. **Choose the language** – all 20 languages; it is also used by the generator afterwards.
4. **Choose the installation folder** (suggested `C:\FM27FaceGenerator`), plus desktop shortcut and start menu.
   Please not under "Program Files" and without accents in the path – Forge can't handle that. The installer shows
   the free space and your graphics card.
5. **Choose the image AI:**
   - **"Install Forge"** (for NVIDIA graphics cards only): downloads Stable Diffusion WebUI Forge (by
     lllyasviel), the image model RealVisXL V5.0 Lightning (by SG161222) and the face extension IP-Adapter FaceID
     (by h94) – each **directly from its creator**, the credits are shown in the window. Needs approx. 25 GB and,
     depending on your internet, 20–60 minutes.
   - **"I already have it"**: choose the folder of your existing Forge – only what's missing is added (model, face
     extension, `--api`).
   - **"Online mode"** (recommended without an NVIDIA card, e.g. AMD): no Forge, images are created by
     Pollinations.AI on the internet.
6. **"Setting up FM27 FaceGenerator"**: progress with remaining time for each step and in total. Forge is unpacked,
   updated, configured for the generator, started for the first time (takes longest), a test image is created and
   face recognition is set up. Afterwards **everything is configured** – including starting Forge with the generator.
   You can cancel at any time; the next run continues from there, finished steps are skipped.
7. **"Start the generator now"** – done.

### 3. Repair

In the generator, tab **Setup** → **"Check / repair setup"**: checks everything and adds what's missing (e.g. if the
face extension didn't work the first time).

### 4. Choose where to save

At the bottom of the window next to **"Save to:"**:

- **"Find FM folder"** – automatically finds `Documents\Sports Interactive\Football Manager …`
  (or your own FM user data folder if you moved it with the Steam launch option `user_data_location="…"`)
  and suggests `…\graphics\faces\FM27 Face Generator` (choose "No" to pick a folder inside the FM directory yourself).
- **"Choose folder…"** – pick any folder.
- **"Open"** – opens the folder in Explorer.

The save location and all other settings are remembered automatically.

> **Tip:** Since you drag the images into the game with FaceDrop, the folder can be anywhere.
> A dedicated subfolder (e.g. `FM27 Faces`) keeps things tidy.

### Changing the language

Any time via the **"Language: …"** button at the bottom right. The interface switches immediately –
settings, gallery and a loaded player list are kept.

Available: Deutsch, English, Español (España), Español (Latinoamérica), Français, Italiano, Nederlands, Dansk, Norsk, Svenska, Polski, Português (Brasil), Português (Portugal), Русский, Türkçe, Ελληνικά, Bahasa Indonesia, 日本語, 한국어, 简体中文.

> **Note:** all translations except German were created with AI and are marked as such in the language
> selection (e.g. "English (AI-translated)"). Suggestions for improvements are welcome.
Countries, hair colours, personalities etc. are translated too. In languages other than German and English,
personalities also show the English FM name, e.g. "Mercenario (Mercenary)".

### Updates

When a new version is available, a notice appears at startup:

- **"Update now"** downloads the new version, replaces the program in its folder and restarts the generator – done.
  Your settings and own files such as `laender.json` are kept.
  (Only works if the program folder is writable, e.g. not inside `C:\Program Files`. Otherwise the button is
  missing and the download page remains.)
- **"Open download page"** opens the page in your browser.
- **"No, I want to play"** closes the window.

 With **"Don't show this version again"** exactly that version is no
longer announced – but the next newer one is. (Turn off: **Output** tab → "Check for updates at startup".
Only a request to GitHub is sent, no personal data.)

Manually: download the new version, extract it and copy the contents of the "FM27 Face Generator" folder over
the old program folder (or replace the old folder with the new one).

> **Once when moving from 1.8.7.1 or older to 1.8.7.2+:** from 1.8.7.2 the generator is a program folder
> (EXE + `_internal`) instead of a single EXE – it starts much faster. Please do this one switch **manually**:
> download the new ZIP, extract it, delete the old `FM27-FaceGenerator.exe` and use the new folder. After that
> "Update now" works automatically again.
What changed is listed in `PatchNotes.txt`.

**Test switch:** with **"Include test versions"** (**Output** tab, next to "Check for updates at startup") the
update notice also offers test versions (pre-releases). Normally leave it off.
Your settings are kept (stored in `%APPDATA%\FM27FaceGenerator`).

### Uninstall

Windows Settings → **Apps** → "FM27 Face Generator" → **Uninstall** (or in the generator tab **Setup** →
"Uninstall …"). Optionally Forge with all models (only if the installer set it up) and the settings are deleted too.
Your created images in the FM folder and FaceDrop are **always** kept.

---

## Usage

### Single images / a whole intake

1. **Player** tab: choose the **country of birth** (typing filters the list) and set the age (default 15–17).
2. Optionally set details on the right under **Look**: hair colour, dye, hairstyle, beard, skin and eye colour, a shirt in your club colours …
   Your own settings take priority over chance (e.g. a chosen skin tone replaces the one from the origin). A chosen
   beard only appears from a suitable age (stubble from 16, full beard from 18, long full beard from 20, very long
   full beard from 23) – younger players get the age-appropriate earlier stage. In a narrow window "Look" sits below
   "Player" (scroll).
3. Enter the **count** at the bottom and click **"Generate images"**.
4. Don't like an image? Click it in the gallery → **"Re-roll"** (replaces the file).
5. In the game, drag the matching PNG onto the player with FaceDrop – **straight from the gallery**
   (drag the thumbnail or the large preview into the FM window) or from the folder as before.

### The "Newly created" and "Gallery" tabs

- **Newly created**: the images from this session (and anything you add via "Load images…") – newest first.
- **Gallery**: **all images in your save folder** (including per-country subfolders), newest first. Use the
  **search box** to filter by file name – e.g. `Mercenary`, `Netherlands` or `16J`. From here you can drag, rename,
  delete and **start an ageing set directly** as well. "Refresh" re-reads the folder.

**File names**: the default is now `Country_AgeJ_Personality_ID`, e.g. `Netherlands_16J_Very-Ambitious_2106529392.png`
(without personality: `Netherlands_16J_2106529392.png`; with the German interface the German names are used).
If you create e.g. 4 images but only need one, you can recognise the others later by their name.
Adjustable in the **Output** tab → "File name".

### Gallery: drag, rename, delete

- **Drag**: hold the left mouse button and drag an image from the gallery into another program
  (FM with FaceDrop, Explorer …). Several selected images are dragged together.
  FM must run in **windowed mode**. If one program runs "as administrator" and the other doesn't,
  Windows blocks dragging – then start both the same way.
- **Select several**: **Ctrl + click** (add/remove) or **Shift + click** (range).
- **Rename**: **"Rename (F2)"** button or the **F2** key – e.g. to the player's name. Ageing sets still work
  afterwards (the info is stored inside the file).
- **Delete**: **"Delete"** button or the **Del** key – after confirmation the images go to the **Recycle Bin**
  (restorable).
- **Copy**: **"Copy (Ctrl+C)"** button or **Ctrl+C** – copies the image file like Explorer does.
  In FM hover over the portrait and press **Ctrl+V** (FaceDrop). Handy when dragging doesn't work (e.g. full screen).

### Working with FaceDrop

The generator detects FaceDrop automatically – even if your FM user data folder lives elsewhere via the Steam
launch option (`user_data_location="…"`). If there are several FaceDrop folders (e.g. the old location kept as a
backup after moving), it takes the one FaceDrop used last. Status and settings: **Output** tab → **FaceDrop**
("Choose folder …" if needed, "Detect automatically" resets it).

> **Important:** Nothing in FaceDrop's folders is **ever changed** – they are only read.

- **Gallery → Show: Save folder | FaceDrop**: with "FaceDrop" you see the images that are already **in the game** –
  per **career** (save game) or "Real players". **"Open"** next to the career selection opens the matching
  folder in Explorer (to remove an image in the game, better: hover over the portrait + Ctrl+Del). The **player ID** is shown too. These images can be viewed,
  copied, dragged and used for an **ageing set** (the new images go to your save folder), but not renamed,
  deleted or re-rolled.
- **✓ in the game**: your own images that FaceDrop has already taken over get a green check mark in the
  generator's gallery (visible as long as you keep your copy – i.e. after "No" when cleaning up, or with "Off").
- **Clean up duplicate images**: when you drop an image onto a player with FaceDrop, FaceDrop copies it into its
  folder – so it exists twice on disk. The generator notices this (at startup and while running) and asks whether
  **your** copy should go to the Recycle Bin. FaceDrop's copy stays, nothing changes in the game. Setting:
  **Output → FaceDrop → Duplicate images**: *Ask* (default), *Clean up automatically* or *Off*.
  Only images created by the generator itself are touched.

### Dual heritage (parents from another country)

In the **Player** tab choose a second country under **"Parents' origin"** and set **"Parents"**:

| Setting | Result | Example |
|---|---|---|
| **Both parents from this country** | Looks like the parents' country | born in Germany, parents from Ghana |
| **One parent (mixed)** | Mixed heritage from both countries | French father, Moroccan mother |
| **Random** | one or the other per image | for a diverse intake |

The distribution is shown right below. "—" means no second origin.

### Importing the player list from Football Manager

This gives every youth player a matching face automatically – with their name as the file name.

**Export in Football Manager (with FM27 Exporter):**
1. Download **FM27 Exporter**: [FM27 Print Screen Export | FM Scout](https://www.fmscout.com/a-fm27-exporter.html)
2. Close FM. In Steam, for Football Manager 27: **Manage → Properties → Installed Files → Browse**. Open the
   `BepInEx` folder and inside it `plugins`. The download contains `FM27Exporter` in the same folder – copy that
   folder in there. The first FM start afterwards takes a few minutes.
3. In the game, open a player list (e.g. squad, youth team or search). **Name**, **Nat** (nationality) and **Age**
   should be visible. Optional: **2nd nationality**, **Personality** and **UID** (unique ID).
4. **Select all players without an image**, move the mouse over the list and press **F8**
   (if at most one player is selected, the whole list is exported).
5. The exporter saves three files (`.html`, `.rtf`, `.csv`) to
   `Documents\Sports Interactive\Football Manager 27\exports`.

**In the generator:**
1. Open the **"Player list (FM import)"** tab on the right → **"Load list…"** → choose **only one** of the three files.
2. Check: players with an **orange** country weren't recognised – select them and fix the country at the bottom ("set").
3. Choose the **file name**: default is `UID` (e.g. `2000123456.png` – FM matches by ID, the player name is stored in the image and shown in the selection). Alternatively `Name` or `Name_UID`.
4. **"With 2nd nationality"** controls how players with two nationalities look (see table above).
5. Choose the **gender** next to the buttons (FM doesn't export it, default: male), then **"Generate for all"**
   (or "For selection" / "Only without image"). The status shows ✓ and the file name.
   Double-click a player to open their image.

Age, country, 2nd nationality and personality come from the list, gender from the choice next to the buttons;
look and background from the settings on the left. Players without a personality in the list get the setting from the "Personality" section of the **Player** tab.
Below the list you can change country, 2nd country and personality for selected players afterwards.
Your own CSV file (e.g. from Excel) works too – header e.g. `Name;Nation;Age;2nd Nation;Personality;UID`.

**FM in another language?** Usually no problem: column names (e.g. *Nome/Età/Nazionalità*, *Nom/Âge*, *名前/年齢/国籍*),
country names (e.g. *Germania*, *Allemagne*, *ドイツ*, *독일*) and personalities are recognised in these languages –
as are the usual FIFA codes such as `GER`, `FRA`, `JPN`. For the languages added in 1.8.7.1 (Dutch, Danish,
Norwegian, Swedish, Polish, Russian, Turkish, Greek, Indonesian, Chinese) the column names are estimated and not yet
checked against real FM exports – if it doesn't work, switch FM to English for the export.

### Personality

In the **Player** tab under the heading **Personality** you choose one of the 40 FM personalities.
It sets the **facial expression** and adds matching **features**, for example:

| Personality | Typical features |
|---|---|
| Mercenary | neck tattoo, gold chain, diamond earrings, designer haircut, smug grin |
| Model Professional / Model Citizen | well-groomed, neat haircut, no jewellery, calm and focused or friendly |
| Perfectionist | perfectly styled, groomed eyebrows, intense gaze |
| Born Leader / Charismatic Leader | confident posture, assured look |
| Temperamental / Unsporting | furrowed brow, scar, dark look, maybe a tattoo |
| Casual / Slack | messy hair, tired look, wrinkled shirt |
| Jovial / Light-Hearted | big warm smile |
| Low Self-Belief | shy, uncertain expression |

- **Intensity**: Subtle (1 feature), Normal (2), Strong (3) – which features are used is randomised per image.
- **Tattoos from**: minimum age for tattoos (default 16). Younger players get e.g. an earring or chain instead.
- **Random**: every image gets a random personality.
- The features of each personality are shown in the tab as soon as you select it.

### Ageing set (the same face at different ages)

1. Select one or **several images** in the gallery (Ctrl/Shift + click, **"Select all"** or **Ctrl+A**).
2. Below the gallery under **"Ageing set"**, either enter fixed ages, e.g. `16, 20, 25, 30, 34`
   (ranges like `25-28` work too) – **or** pick e.g. `4` in the spin box **"or older by … years"**: every selected
   image then gets 4 years older, whatever its age was (the fixed list is greyed out).
3. Click **"Create"**. The age in the file name changes too: `Germany_16J_Ambitious_123.png` becomes
   `Germany_20J_Ambitious_123.png`. Without an age in the name (e.g. renamed), `_20J` is appended.

4. **Personality:** below it, **"Personality: Automatic (FM export)"**. If a player list from FM was loaded, every
   player takes his **current personality from FM** when ageing (and with "Season +1"), e.g. after a mentoring
   group. The face stays, expression and style adapt. You can also pick a personality by hand.

**Other images** (not made by the generator, e.g. real photos) can be aged too (local Forge only). They are
analysed first: **age, nationality, 2nd nationality and personality** from the FM export (matched by the player ID
in the FaceDrop file name), **gender and hair** from Forge's image description, **skin tone** measured. A window
shows everything with its source – check, change if needed and click **"Continue – age"**.

**Face extension (optional):** Setup tab → tick **"Keep the face when ageing"** and click **"Download (approx.
1.9 GB)"** (the Forge folder must be set). Restart Forge once. Forge then gets the base face as a reference
(IP-Adapter FaceID) and the person stays much more recognisable.

**Own language:** the language window has **"Export language…"** (CSV for Excel) and **"Import language…"**.
Imported languages are marked **"(not from the generator)"**; broken texts or wrong placeholders are rejected.

### Replace in game, season and undo (Gallery → FaceDrop)

- Tick **"Replace in game"**: the new image gets the FaceDrop name (e.g. `newgen_2002044702.png`) and replaces the
  image in the game – FM shows it right away. If several ages are created, the **lowest** goes into the game, the
  others go to the save folder.
- The old images are backed up first: **save folder\Sicherungskopie\<date time>\<career>\**.
  The red button **"Delete backup"** at the bottom left empties this folder (into the Windows Recycle Bin).
- All new images are first collected in a queue and only moved into the game **all at once at the end**. There is
  **only one question at the start** – then everything runs through (ideal overnight). If an image fails it's
  retried once and otherwise skipped; a summary is shown at the end.
- **"Season: career +1 year"**: ages all players of the selected career by 1 year and replaces them.
- **"Undo last replacement"** restores the backed-up images.
- The status bar shows the **remaining time** ("approx. 9 min left") and at the end the average time per image.
- Only with **local Stable Diffusion (Forge)** – online would be too slow and look more artificial.

Origin, hair, clothing, personality etc. stay the same; from the mid-20s more mature features are added,
from the early 30s fine lines and later grey temples.

**Ageing set for older images (later on):** click **"Load images…"** at the top right of the gallery and choose
previously created images (multi-select with Ctrl/Shift). Then select an image as above and click "Create".
The new images are saved in the same folder as the loaded image.

| Image | What happens |
|---|---|
| Created with **version 1.7 or later** | All info is stored invisibly inside the PNG – the ageing set hits exactly the same person. FM and FaceDrop are not affected. |
| Created with an **older version** | The info (seed, description) is taken from `generiert.csv` in the same folder – only the age is swapped. |
| **Other image** without info | Only possible with **local Stable Diffusion**: the image itself is used as a template, the description comes from the current settings. |

Tip: keep `generiert.csv` in the image folder – it's the "memory" for older images.

> **Honest note:** with the **online AI** the person looks *similar* at every age but isn't always exactly
> the same. With **local Stable Diffusion** the original image is used as a template (image-to-image) –
> the face is preserved much better.

---

## Which image AI is used?

The faces are created by an image AI; the program then crops them and scales them to 250 × 250 px.
Choose in the **Setup** tab:

| Option | Pros | Cons |
|---|---|---|
| **Pollinations (online, free)** – default | No account, no graphics card needed, ready to go | Internet required, without a key only **1 image every 45 seconds** |
| **Local: Stable Diffusion WebUI** (AUTOMATIC1111 / Forge) | Offline, no limits, best quality with photorealistic models, better ageing sets | Own installation + NVIDIA graphics card (approx. 6–8 GB VRAM or more) |

**Pollinations without a key:** 1 image every 45 seconds is allowed. The program respects this automatically
and shows the waiting time at the bottom ("Free limit … 30 s left"). 20 images take about 15 minutes – just let it run.
The "pollinations.ai" watermark added at the bottom right without a key is cropped off automatically.

**Faster with a key:** get a key at *enter.pollinations.ai* (images then cost a small amount of credit)
and enter it under "API key" in the *AI* tab. This removes the waiting time and the watermark.

**Local:** see the next section.

---

## Setting up local Stable Diffusion (free, unlimited, best quality)

> **The installer does this for you (`FM27-Setup.exe` → "Install Forge").** The following steps are only for
> setting up Forge by hand.

Runs entirely on your PC: no internet needed, no waiting, no watermark, no costs apart from electricity.
Ageing sets work much better (the face stays recognisably the same person).

**Requirements:** NVIDIA graphics card with at least 6 GB VRAM (8 GB+ recommended), approx. 25 GB of free disk space.
An RTX 3060 / 4060 or better is ideal – e.g. an **RTX 4080 Laptop GPU (12 GB)** creates an image in about 5–10 seconds.

> For large graphics cards, Windows sometimes shows a wrong "Adapter RAM" value (e.g. 1,048,576 bytes) –
> that's a known display bug and not a problem.

### Step 1 – Update the graphics driver
Install the latest driver via the **NVIDIA App** (or nvidia.com → Drivers). Restart afterwards.

### Step 2 – Download Stable Diffusion WebUI Forge
1. Open the GitHub page **"lllyasviel/stable-diffusion-webui-forge"**.
2. In the **"Installing Forge"** section (or under *Releases*), download **one** one-click package –
   recommended: **`webui_forge_cu121_torch231.7z`** (approx. 1.7 GB, Python included).
   You don't need the other variants.
   > **Download stuck at "1.7 GB of 1.7 GB" / "Unconfirmed … .crdownload"?**
   > The file is complete, Chrome is just waiting for your confirmation: press **Ctrl + J** in Chrome
   > and click **"Keep"** or **"Download anyway"**. You may also need to wait for the virus scan to finish.
   > Afterwards the file has its proper name `webui_forge_….7z`.
3. Extract it with **7-Zip** (free, 7-zip.org) – ideally into a short path **without spaces**,
   e.g. `C:\AI\Forge`. Not into "Program Files" or onto the desktop.

### Step 3 – One-time setup
1. In the Forge folder, double-click **`update.bat`** and wait until the window closes.
2. Double-click **`run.bat`**. The first start takes **10–20 minutes** (downloads packages and a default model).
   It's ready when the browser opens with the Forge interface, or the black window shows
   `Running on local URL: http://127.0.0.1:7860`.
3. Close Forge again (close the black window).

### Step 4 – Enable the interface for the generator
1. Open the **`webui`** subfolder inside the Forge folder.
2. **Right-click `webui-user.bat` → "Edit"** (opens Notepad).
3. Change the line `set COMMANDLINE_ARGS=` to:
   ```
   set COMMANDLINE_ARGS=--api
   ```
4. Save and close.

### Step 5 – Download a photorealistic model
The bundled default model produces rather artificial faces. Much better for real player photos is **RealVisXL**:
1. Search for **"RealVisXL V5.0"** on **civitai.com** (free account) or **huggingface.co**.
2. Download the file `RealVisXL_V5.0…safetensors` (approx. 6.5 GB).
3. Put it into the **`webui\models\Stable-diffusion`** folder in the Forge directory.

Alternatives with similarly good results: "Juggernaut XL", "epiCRealism XL".

**Normal or "Lightning"?** Both RealVisXL variants work. *Lightning* is about 5× faster
(only ~6 steps), the normal version slightly more detailed. The generator detects Lightning/Turbo models
automatically and then uses suitable values (6 steps, CFG 1.5, sampler DPM++ SDE Karras) –
you don't need to change anything.

### Step 6 – Start and connect
1. Start **`run.bat`** and wait until the Forge interface appears in the browser.
2. In Forge, on the **"Txt2img"** tab, set **"UI"** to **"xl"** in the bar at the very top and choose the
   **RealVisXL** model under **"Checkpoint"** (once – it's remembered).
   You don't need the "Checkpoint Merger", "Img2img", "Extras" etc. tabs.
3. In the FM27 Face Generator: **Setup** tab → image AI **"Local: Stable Diffusion WebUI"**.
   Size 1024 px and "no pause" are set automatically.
4. Click **"Test connection"** – you should see "Connection OK" and the RealVisXL model.
5. Generate images as usual. Forge (the black window) must stay open.

**Recommended values** (preset): generation size 1024, 30 steps, CFG 5
(automatically 6 steps, CFG 1.5 for Lightning models).

| Problem | Solution |
|---|---|
| "No connection to http://127.0.0.1:7860" | Forge isn't running – start `run.bat` and wait until the interface appears |
| "The interface (API) is turned off" | Step 4: add `--api` to `webui\webui-user.bat`, restart Forge |
| Faces look artificial/painted | Select the RealVisXL model at the top of Forge (steps 5/6) |
| "Out of memory" error | Set the generation size to 768 or close other programs (games!) |
| Laptop: very slow | Plug in the laptop, set Windows power mode to "Best performance" |

Tip: running Football Manager and Forge at the same time works, but better generate images beforehand –
both need video memory.

### Start Forge automatically with the generator

**Setup** tab → click **"…"** next to **"Forge folder"** and choose Forge's main folder (where `run.bat` and
`update.bat` are, e.g. `C:\AI\Forge`). Then tick **"Start and stop Forge with the generator"**.

- From the next start on, Forge boots **invisibly in the background** (the bottom shows "Forge is starting …",
  usually 30–90 seconds), without opening a browser window.
- When you **close the generator**, Forge is shut down too – but only if the generator started it.
  If Forge was already running, it stays on.
- **"Start now"** starts Forge immediately without restarting the generator.
- If something goes wrong, Forge's log is in `%APPDATA%\FM27FaceGenerator\forge.log`.

---

## Customising countries / distributions

The ethnicity distributions per country are rough approximations. To adjust or extend them:
rename `laender.beispiel.json` to **`laender.json`**, put it **next to the EXE** and edit it (e.g. with Notepad).
Country keys are the German country names used internally (e.g. `Deutschland`, `Färöer`).

```json
{
  "Färöer": { "en": "Faroe Islands", "mix": { "EUR_N": 100 } }
}
```

Ethnicity codes: `EUR_N` (Northern Europe), `EUR_W` (Western/Central Europe), `EUR_S` (Southern Europe),
`EUR_E` (Eastern Europe), `BALKAN`, `CAUCASUS`, `MIDEAST`, `AFR_N` (North Africa), `AFR_W` (West Africa),
`AFR_C` (Central/Southern Africa), `AFR_E` (East Africa), `AFRO_DIA` (Afro-Caribbean/African American),
`LAT` (Latin America), `INDIG` (indigenous), `ASIA_E`, `ASIA_SE`, `ASIA_S`, `ASIA_C`, `PACIFIC`, `MIXED`.

Countries the program doesn't know still work – the AI then decides from the country name alone.

---

## Keyboard use

- **Country and personality fields**: click into the field and type (e.g. `Ivo` or `merc`) – the filtered list opens with the best match highlighted (Ivory Coast). **↑/↓** moves within the list, **Enter** confirms, **Esc** closes.
- **All other drop-downs**: click and type – the list opens and jumps to the matching entry (e.g. `bl` → Blond/Black), **Enter** confirms.
- **Gallery**: **F2** = rename, **Del** = Recycle Bin, **Ctrl+C** = copy image (in FM: Ctrl+V), **Ctrl/Shift + click** = select several.

## Shirt in club colours

**Look** tab: choose **Clothing** (e.g. "Jersey without logo"), **Shirt colour**, **Pattern** (plain, vertical stripes,
horizontal hoops, contrasting sleeves, contrasting collar) and **Second colour**.
With **"Club preset → Save…"** the generator remembers the combination under a name (e.g. "My club") –
later just pick it from the list.

## Tips for realistic results

- The default is **"Transparent (FM cut-out)"** – cropping and cut-out are modelled on real FM facepack images
  (the head fills the image, hair reaches the top edge, neck and collar at the bottom).
- Adjust **Zoom** and **Face height** (Output tab) to match your other facepack images if needed
  (default: zoom 2.1 / face height 0.5 – with shoulders; tight like before: 1.6 / 0.56).
- A **training top** in club colours (Look tab → Shirt colour) looks like a club media day photo.
- Keep **skin details** enabled – slight blemishes/freckles look less "AI-smooth".
- Add your own English keywords in the **Extra** field, e.g. `green eyes, small scar on chin`.

## Troubleshooting

**Installer: download fails** (e.g. "Connection aborted … PermissionError")? Usually your antivirus or its web
protection interrupted the installer's connection – downloading in the browser still works. The installer then shows
a window with **"Download in browser"** and **"Open folder"**: download the file, put it into the folder shown,
click **"Try again"** – the file is detected and the download is skipped. If the unpacker (7-Zip) can't be
downloaded, the installer automatically uses the unpacker built into Windows.

| File | Link | Folder (for installation folder `C:\FM27FaceGenerator`) |
|---|---|---|
| `7zr.exe` | https://www.7-zip.org/a/7zr.exe | `C:\FM27FaceGenerator\downloads` |
| `webui_forge_cu121_torch231.7z` | https://github.com/lllyasviel/stable-diffusion-webui-forge/releases/download/latest/webui_forge_cu121_torch231.7z | `C:\FM27FaceGenerator\downloads` |
| `RealVisXL_V5.0_Lightning_fp16.safetensors` | https://huggingface.co/SG161222/RealVisXL_V5.0_Lightning/resolve/main/RealVisXL_V5.0_Lightning_fp16.safetensors | `C:\FM27FaceGenerator\downloads\models\Stable-diffusion` |
| `ip-adapter-faceid-plusv2_sdxl.bin` | https://huggingface.co/h94/IP-Adapter-FaceID/resolve/main/ip-adapter-faceid-plusv2_sdxl.bin | `C:\FM27FaceGenerator\downloads\models\ControlNet` |
| `ip-adapter-faceid-plusv2_sdxl_lora.safetensors` | https://huggingface.co/h94/IP-Adapter-FaceID/resolve/main/ip-adapter-faceid-plusv2_sdxl_lora.safetensors | `C:\FM27FaceGenerator\downloads\models\Lora` |

With an existing Forge ("I already have it") the models go straight into Forge's `models\…` folders – the window in
the installer always shows the right folder.

**Images take too long (local)?** After each run the status bar shows e.g. "Ø 6.1 s per image (AI 4.9 s,
post-processing 1.2 s)", every single time is in `%APPDATA%\FM27FaceGenerator\timing.log`. If the AI part is high:
plug the laptop in and use the best-performance mode, have a Lightning/Turbo model active in Forge (e.g. RealVisXL
Lightning), "Generation size" 1024 or 896. The pause between images now only applies online.

| Problem | Solution |
|---|---|
| Long waiting time between images | Normal without a key (free limit 45 s). For more speed: enter an API key (Setup tab) |
| "Pollinations rejected the request" (HTTP 401/403) | Check or enter the API key in the Setup tab |
| Features (e.g. tattoo) missing from the image | Choose intensity "Strong" or "Re-roll" – the AI doesn't render every detail every time. More reliable: put a tattoo LoRA (file name containing "tattoo") into Forge's `models\\Lora`, it is used automatically |
| "Local Stable Diffusion WebUI not reachable" | WebUI isn't running or was started without `--api`; check the address |
| Face not centred | Adjust zoom/face height in the Output tab or "Re-roll" |
| First image takes long ("One-time download of the cut-out model") | Normal: for the first transparent image the AI cut-out model (approx. 170 MB) is downloaded once and stored in `%APPDATA%\FM27FaceGenerator\models` |
| Background remnants at hair/edges | "Re-roll" or choose background "White"/"Light grey" (then without cut-out) |
| Players in the list are orange | Country not recognised → select them and use "set" for the country |
| List isn't recognised | Show at least the columns Name + Nat (or Age) in FM and export again |

## Building it yourself (for tinkerers)

Install Python 3.10+ and double-click `build.bat` → folder `dist\FM27-FaceGenerator\` (with the EXE).
To run without building an EXE: `pip install -r requirements.txt` and `python run.py`.

**Adding or improving translations:** all texts live in `fm27facegen/locales.py` (one line per text with the
first 8 languages side by side), further languages one file each in `fm27facegen/lang/`, country names in
`fm27facegen/country_names.py` and `country_names_extra.py`. A test checks that every text
exists in all languages with the same placeholders.

## Further ideas

- **Classic facepack format**: files as `r-<UID>.png` + an automatically generated `config.xml` (usable without FaceDrop).
- **More AI providers**: ComfyUI (local) or paid services with very high quality.
- **Style matching**: automatically adapt colour look/brightness to a reference image from your facepack.

## Notes

- The faces are AI-generated and don't show real people.
- When generating online, only the description of the face is sent to the service – no player names
  and no personal data.
