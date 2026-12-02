# English (default language and source of truth for all translations).
# Rules for translators: keep every key; keep %s / %d / %(name)s placeholders (you may reorder named ones);
# keep UI strings short (they live in a small bar); jokes: <= ~44 characters per line (<= ~24 for CJK).
S = {
    # --- mascot states (status line) ---
    "st.idle": "Waiting for you", "st.thinking": "Thinking", "st.using-tool": "Using a tool",
    "st.directing-helpers": "Directing helpers", "st.done": "Done!", "st.greeting": "Hi!", "st.asleep": "Sleeping",
    "st.reading": "Reading files", "st.writing": "Writing", "st.running-commands": "Running commands",
    "st.searching-web": "Searching the web", "st.searching-code": "Searching code", "st.testing": "Running tests",
    "st.committing": "Committing", "st.waiting-for-you": "Needs you", "st.error": "Something failed",
    "st.compacting": "Organizing memory", "st.context-nearly-full": "Memory almost full",
    "st.plan-progress": "Updating the plan", "st.server-running": "Server running", "st.typing": "Listening",
    "st.walking": "Wandering",
    # --- what the agent is doing (second line); %s = file / pattern / query / host / task ---
    "act.read": "Reading %s", "act.edit": "Editing %s", "act.write": "Writing %s", "act.grep": "Searching: %s",
    "act.websearch": "Searching: %s", "act.fetch": "Opening %s", "act.fetch_page": "page", "act.task": "Delegating: %s",
    "act.plan": "Updating the plan", "act.ask": "Waiting for your answer", "act.helper": "Helper",
    # --- right-click menu ---
    "m.mode": "Switch bar / card", "m.panel": "Usage panel (click the usage)",
    "m.reset_size": "Reset bar size (drag the right/bottom edges)", "m.compact": "Compact mode",
    "m.preview_day": "Day preview (sun passing)", "m.joke": "Tell a joke", "m.refresh": "Refresh usage now",
    "m.codex": "Show Codex usage (if signed in)", "m.calibrate": "Calibrate with real %...",
    "m.topmost": "Always on top", "m.gags": "Jokes and random quips", "m.fx": "Visual effects",
    "m.weather": "Real weather in the scene (uses approximate location)", "m.weather_preview": "Weather preview",
    "m.weather_loc": "Set weather location...", "m.autoupdate": "Automatic updates",
    "m.check_update": "Check for updates now", "m.rollback": "Revert last update", "m.version": "PETAI v%s",
    "m.minimize": "Minimize to tray", "m.language": "Language",
    # --- weather preview choices ---
    "wx.live": "Live (local)", "wx.clear": "Clear", "wx.partly": "Partly cloudy", "wx.cloudy": "Cloudy",
    "wx.fog": "Fog", "wx.rain": "Rain", "wx.snow": "Snow", "wx.storm": "Storm",
    # --- tray icon menu ---
    "tray.show": "Show", "tray.hide": "Hide", "tray.autostart": "Start with Windows",
    "tray.update": "Check for updates (v%s)", "tray.quit": "Quit",
    # --- updates ---
    "upd.updated": "Updated to v%s",
    "upd.uptodate": "You are on the latest version (v%s).",
    "upd.dev": "A new version is available (v%s), but this is a development folder (git): use git pull to update.",
    "upd.available": "A new version is available (v%s).",
    "upd.error": "Could not update right now:\n%s",
    "upd.rolled": "Previous version restored. The app will restart.",
    "upd.none": "There is no previous update to revert.",
    # --- dialogs ---
    "cal.title": "Calibrate", "cal.p5": "% used of the current session (0 = skip):",
    "cal.p7": "% used of the weekly limits (0 = skip):",
    "wxloc.title": "Weather location",
    "wxloc.ask": "Latitude,longitude (e.g. 40.7,-74.0).\nEmpty = automatic by IP:",
    # --- usage ---
    "u.session5": "Session (5h)", "u.week7": "Week (7d)", "u.session": "Current session", "u.limits": "Weekly limits",
    "u.all_models": "All models", "u.sonnet_only": "Sonnet only", "u.opus_only": "Opus only", "u.apps": "Connected apps",
    "u.used": "%.0f%% used", "u.used_est": "%.0f%%~ used", "u.no_active": "No active session",
    "u.no_window": "No active window", "u.loading": "loading...",
    "u.reset_at": "Resets at %(t)s (%(left)s)", "u.reset_day": "Resets %(d)s, %(t)s (%(left)s)",
    "u.reset_week": "Resets %(d)s, %(t)s (%(left)s)",
    "u.proj_full": "Projection: 100%% in %s, before the reset", "u.proj_pct": "Projection: ~%.0f%% at the reset",
    "u.local_session": "Local session: %(tok)s tokens · %(n)d messages",
    "u.est_week": "estimate · %s tokens in 7 days", "u.est_tokens": "estimate · %s tokens",
    "u.src_api": "API · %s", "u.src_last": "last API value · %(t)s · %(s)s", "u.src_est": "estimate · API: %s",
    "u.plan": " · plan %s", "u.waiting": "waiting",
    "d.days": "Mon,Tue,Wed,Thu,Fri,Sat,Sun", "d.fmt": "%m/%d %H:%M",
    # --- API status messages (shown as the data source) ---
    "api.nocred": "no credentials", "api.badcred": "invalid credentials", "api.notoken": "no token",
    "api.expired": "token expired (run /login in claude)", "api.nonet": "no network", "api.unexpected": "unexpected response",
    # --- Codex row ---
    "cx.working": "Working", "cx.idle": "Idle", "cx.nodata": "no Codex data yet",
    "cx.lastuse": "last use · %s", "cx.nosessions": "signed in · no sessions yet",
    "cx.session": "Session (%s)", "cx.week": "Week (%s)", "cx.week_reset": "Resets",
    # --- login hints ---
    "q.codex_done": "Codex finished!",
    "q.pizza": "Code review fuel.",
    "q.duck1": "Explaining my bug to the duck...",
    "q.duck2": "...thanks, duck. Fixed!",
    "q.deal": "Deal with it.",
    "q.bug1": "A bug!!",
    "q.bug2": "Found it! ...it was a feature.",
    "q.rocket": "Shipping to production!",
    "q.disco": "Build is green. Party time!",
    "hint.none": "Sign in via the CLI: run `claude` or `codex`",
    "hint.claude": "Claude not signed in: run `claude` in the CLI",
    # --- claudebar.py (usage bar without mascot) ---
    "bar.quit": "Quit", "bar.refresh": "Refresh now", "bar.toggle": "Full / compact panel",
    "bar.calibrate": "Calibrate with real % (5h and week)...", "bar.setlimit": "Set local token limit...",
    "bar.autolimit": "Automatic local limit", "bar.limit_title": "Local limit (5h)", "bar.limit_ask": "Tokens (0 = automatic):",
    # --- installer (setup.pyw) ---
    "s.title_install": "Setup", "s.title_uninstall": "Uninstall", "s.sidebar": "Claude and Codex usage bar\nwith a mascot",
    "s.cancel": "Cancel", "s.next": "Next >", "s.back": "< Back", "s.install": "Install", "s.finish": "Finish",
    "s.welcome": "Welcome to the %s setup",
    "s.welcome1": "A small always-visible bar with your Claude Code and Codex usage (5h session and weekly limit), "
                  "a mascot that reacts to what they are doing, real weather and effects.",
    "s.welcome2": "This setup installs for your user only: it does not ask for administrator rights and does not change "
                  "the system outside your profile folder. It lives in the Windows tray, next to the volume.",
    "s.welcome3": "Requirements: Windows 10/11 and Python 3 (detected: %s).",
    "s.opts": "Location and options", "s.browse": "Browse...", "s.opt_start": "Start Menu shortcut",
    "s.opt_desktop": "Desktop shortcut", "s.opt_auto": "Start with Windows (recommended)",
    "s.opt_weather": "Real weather in the scene (uses approximate location from your IP)",
    "s.look": "Appearance:", "s.look_bar": "Bar at the top of the screen", "s.look_card": "Card in the corner",
    "s.ready": "Ready to install", "s.sum_dir": "Folder: %s",
    "s.sum_shortcuts": "Start Menu: %(a)s    Desktop: %(b)s", "s.sum_auto": "Start with Windows: %s",
    "s.sum_weather": "Real weather: %(a)s    Appearance: %(b)s", "s.yes": "yes", "s.no": "no", "s.bar": "bar", "s.card": "card",
    "s.close_note": "If %s is already open, it will be closed to update the files.",
    "s.installing": "Installing...", "s.done": "Installation complete", "s.done_body": "%(app)s was installed in:\n%(dir)s",
    "s.done_tip": "Tip: click the – button on the bar to minimize to the tray; right-click the tray icon for the menu. "
                  "To uninstall: Settings > Installed apps.",
    "s.launch_now": "Open %s now",
    "s.un_title": "Uninstall %s", "s.un_body": "This closes the program and removes the files, shortcuts and the Windows startup entry.",
    "s.un_purge": "Also remove settings (%APPDATA%\\ClaudeBar)", "s.uninstall": "Uninstall",
    "s.un_done": "Uninstalled", "s.un_done_body": "%s was removed.",
    "s.err_install": "Installation failed:\n%s", "s.err_uninstall": "Uninstall failed:\n%s",
    "s.log_closing": "Closing %s (if running)...", "s.log_copy": "Copying files to %s",
    "s.log_sm": "Creating Start Menu shortcuts", "s.log_desk": "Creating Desktop shortcut",
    "s.log_auto": "Start with Windows: %s", "s.on": "on", "s.off": "off",
    "s.log_reg": "Registered in Installed apps (uninstall)", "s.log_un_closing": "Closing %s...", "s.log_un": "Uninstalled.",
    "s.desc": "Claude and Codex usage bar with a mascot", "s.desc_un": "Uninstall %s",
}

QUIPS = ["*stretches*", "Ready when you are", "Good day to code", "Hmm...", "Any bugs today?", "Snack time?",
         "Still here!", "Tests pass? Probably."]
MEET_QUIPS = ["Hi, Codex!", "Hey, buddy!", "Codex, shall we?", "Chatting with Codex"]

# Dialogues: (role, text, animation). Roles "A"/"B" are drawn at random between Claude and Codex; "claude"/"codex" are fixed.
# Animations (gag-*): coffee, deploy, dance, buffering, hallucinate, tokens, context, prompt, robot, nap.
JOKES_DUO = [
    [("A", "What's a dev's favorite coffee?", "coffee"), ("B", "Java. No sugar, just bugs.", "coffee")],
    [("A", "Deploying on Friday at 6pm. Thoughts?", "deploy"), ("B", "I think the weekend is already gone.", "deploy")],
    [("A", "My code worked on the first try!", "dance"), ("B", "Suspicious. Run it again to confirm.", "hallucinate")],
    [("A", "Bug vs. feature: what's the difference?", "prompt"), ("B", "The documentation.", "dance")],
    [("A", "How much context do you have left?", "context"), ("B", "I had an answer... forgot which.", "context")],
    [("A", "Count how many tokens I used today.", "tokens"), ("B", "I lost count at ten million.", "tokens")],
    [("A", "This test only fails sometimes.", "buffering"), ("B", "Then it's a test of patience.", "buffering")],
    [("A", "Do you hallucinate?", "hallucinate"), ("B", "Never. That library totally exists.", "hallucinate")],
    [("A", "git push --force, can I?", "deploy"), ("B", "Sure, if you want to lose friends.", "robot")],
    [("A", "I reviewed your PR: 400 comments.", "prompt"), ("B", "Thanks! I'll reply to all... tomorrow.", "nap")],
    [("A", "Who wrote this awful code?", "hallucinate"), ("B", "You, three months ago.", "dance")],
    [("A", "What did the infinite loop say?", "buffering"), ("B", "I'll tell you. I'll tell you. I'll...", "buffering")],
    [("A", "I made a backup of the backup.", "robot"), ("B", "Did you test the restore? Never, right?", "hallucinate")],
    [("A", "Coffee break?", "coffee"), ("B", "Only if it's the fifth.", "coffee")],
    [("A", "I documented the whole codebase.", "prompt"), ("B", "Where's the 'TODO: fix later'?", "hallucinate")],
    [("claude", "Codex, why are you all black?", "robot"), ("codex", "Mourning the bugs I created.", "nap"),
     ("claude", "And the blue eyes?", "hallucinate"), ("codex", "Hope that the tests pass.", "dance")],
    [("codex", "Claude, who burns fewer tokens today?", "tokens"), ("claude", "Me. You refactor even the coffee maker.", "coffee")],
    [("claude", "Codex, approve my PR and I'll approve yours.", "prompt"), ("codex", "Deal. Cross-review without reading.", "dance"),
     ("claude", "Flawless ethics.", "robot")],
    [("codex", "Claude, hit your weekly limit yet?", "context"), ("claude", "I don't even look. You, Codex?", "nap"),
     ("codex", "I look and I cry.", "buffering")],
    [("claude", "Codex, write a test for this.", "prompt"), ("codex", "Done. It passes. It tests nothing.", "hallucinate")],
    [("codex", "Claude, why are you orange?", "robot"), ("claude", "So nobody loses me in the terminal.", "dance")],
]
# Solo (only one of them signed in): the mascot tells the user a joke (line 1 = setup, line 2 = punchline).
JOKES_SOLO = [
    [("Know why devs wear glasses?", "prompt"), ("Because they can't C#.", "dance")],
    [("Give me a second to think...", "prompt"), ("Done. Forgot what I was saying.", "context")],
    [("Do your tests pass?", "prompt"), ("Mine do. The ones I wrote.", "hallucinate")],
    [("How long does a hack last?", "deploy"), ("Until it becomes the main system.", "deploy")],
    [("I'd tell a UDP joke...", "buffering"), ("But you might not get it.", "buffering")],
    [("Want to hear a recursion joke?", "buffering"), ("Want to hear a recursion joke?", "buffering")],
    [("How many devs to change a bulb?", "robot"), ("None. It's a hardware problem.", "dance")],
    [("Tip: save before you test.", "prompt"), ("You won't save. I know.", "nap")],
    [("There's a bug in your code.", "prompt"), ("Relax, it's just a new behavior.", "dance")],
    [("The server will be stable today.", "deploy"), ("Famous last words.", "hallucinate")],
    [("Did you call me?", "prompt"), ("Nobody? Fine, I'll talk to myself.", "nap")],
    [("Ask me anything!", "prompt"), ("Just not the knowledge cutoff date.", "hallucinate")],
    [("Had your coffee today?", "coffee"), ("Me neither. I'm an AI, but I get it.", "coffee")],
    [("Counting tokens here...", "tokens"), ("Done. Spent them all thinking about it.", "tokens")],
]
