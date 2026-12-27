# Get a free Oracle server (Hyderabad, beginner guide)

This gets you a free Oracle Cloud ARM server (2 cores, 12 GB memory). Your PC keeps asking Oracle for one until it says yes. That can take hours or many days, and success is not guaranteed.

## Before you start

You need:

- A Windows PC, plugged into power, with internet
- An Oracle Cloud account with home region **India South (Hyderabad)** (other regions should work too, the script reads your region from your account settings)
- The file `grabber.py` from this page: click it, then click the download button

To open PowerShell: press the Windows key, type `powershell`, press Enter. Every command here goes into PowerShell on your PC. Paste with a right click, then press Enter.

## Step 1: Install Python

1. Download Python for Windows from [python.org/downloads](https://www.python.org/downloads/).
2. Open the downloaded file and click Install. If you see **Add python.exe to PATH**, tick it.
3. Close PowerShell, open it again, and run:

```
py -m pip install oci
```

The first time, it may download Python and ask a question. Type `y` and press Enter.

You do not need to create any network, subnet or rules. The script does that.

## Step 2: Get your API key

1. Sign in at [cloud.oracle.com](https://cloud.oracle.com).
2. Click the **person icon** at the top right.
3. Click **User settings** (it may show as **My profile** or your email).
4. Open **Tokens and keys** (on some screens **API keys** in the left menu).
5. Click **Add API key** and keep **Generate API key pair** selected.
6. Click **Download private key**.
7. Click **Add**.
8. Copy the text box that starts with `[DEFAULT]`.

Run this. If Notepad asks to create a new file, click **Yes**. Paste, save and close:

```
mkdir $HOME\.oci -Force; notepad $HOME\.oci\config
```

Then move the downloaded key:

```
Move-Item $HOME\Downloads\*.pem $HOME\.oci\
```

Check that it moved. You should see a file ending in `.pem`:

```
dir $HOME\.oci
```

> Never share the key file or that text with anyone. They give full control of your account.

## Step 3: Start the grabber

With `grabber.py` in your Downloads folder, run:

```
mkdir C:\oracle -Force; Move-Item $HOME\Downloads\grabber.py C:\oracle\ -Force
```

```
cd C:\oracle; py grabber.py
```

**No free server right now** is normal. It tries again every 2 minutes.

## Leave it running all night

- Do not click inside the PowerShell window. If its title says **Select**, press Esc.
- Keep the charger plugged in.
- Do not close the PowerShell window or the laptop lid.
- Do not click Sleep or Shut down. The screen may turn off.
- If the PC restarts, run the start command again.

To stop it, press Ctrl + C.

## Optional: Telegram alert

1. In Telegram, open **@BotFather**, send `/newbot` and answer the questions.
2. Copy the **token**.
3. Open your new bot, press **Start**, send `hi`.
4. In your browser, open this address with your token in place of `TOKEN`:

```
https://api.telegram.org/botTOKEN/getUpdates
```

5. Copy the number after `"chat":{"id":`.
6. Run this, put the token on line 1 and the number on line 2, save and close:

```
notepad C:\oracle\telegram.txt
```

7. Restart the grabber.

If the page in item 4 shows `"result":[]`, send `hi` to your bot again and refresh.

## When you get the server

The window shows the IP address and login command. They are also saved in `C:\oracle\server.txt`. Run the login command in PowerShell and type `yes` if asked. Keep the file `oracle_key` in your `.ssh` folder safe.

> Oracle may take back a free server that stays idle for 7 days (CPU, network and memory all under 20%). See [Always Free resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/resourceref.htm).

## Problems

| You see | What to do |
| --- | --- |
| `py` is not recognized | Close PowerShell and open it again. If it still fails, install Python again |
| `No module named oci` | Run `py -m pip install oci` |
| Config file not found | Do Step 2 again |
| Private key not found | Check the `.pem` file is in the `.oci` folder |
| Stopped: 401 | A new key can take a few minutes. Wait 5 minutes and start again. Check the PC clock is correct. If it still fails, do Step 2 again |
| Stopped: LimitExceeded | You already have a server or used the free limit |
| Too many requests | Nothing. It waits and tries again |
