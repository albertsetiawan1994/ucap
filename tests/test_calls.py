"""When does Ucap ask whether to record a meeting? Windows itself is asked only in the last test."""
from ucap import calls

MEET = (1, "chrome.exe", "Meet \u2013 abc-defg-hij - Google Chrome")
MAIL = (2, "chrome.exe", "Kotak Masuk - Gmail - Google Chrome")
ZOOM_HOME = (3, "Zoom.exe", "Zoom Workplace")


def play(*steps, watch=None):
    """Runs (seconds, programs using the microphone, open windows) in 5-second looks; returns what was reported when."""
    watch, now, out = watch or calls.Watch(), 0, []
    for seconds, users, windows in steps:
        for _ in range(seconds // 5):
            event = watch.check(set(users), list(windows), now)
            if event is not None:
                out.append((now, event))
            now += 5
    return out


def test_asks_once_per_meeting_and_again_for_the_next_one():
    on, off = ({"zoom.exe"}, [ZOOM_HOME]), ((), [ZOOM_HOME])
    assert play((3600, *on)) == [(10, "Zoom")]                     # not at the first sound test, and only once
    assert play((600, *on), (15, *off), (600, *on)) == [(10, "Zoom")]   # moved to a breakout room
    assert play((600, *on), (60, *off), (600, *on)) == [(10, "Zoom"), (630, ""), (670, "Zoom")]
    assert play((5, *on), (60, *off)) == []                        # a sound test


def test_another_app_right_after_the_first_meeting_is_a_new_meeting():
    assert play((60, {"zoom.exe"}, []), (60, {"ms-teams_modulehost.exe"}, [])) == [
        (10, "Zoom"), (70, "Microsoft Teams")]


def test_browser_needs_a_meeting_title_but_keeps_the_meeting_in_other_tabs():
    chrome = {"chrome.exe"}
    assert play((600, chrome, [MAIL])) == []                       # voice typing, a voice chat with an AI
    assert play((60, (), [MEET])) == []                            # the tab alone is no meeting
    assert play((60, chrome, [MEET]), (600, chrome, [MAIL]), (60, chrome, [MEET])) == [(10, "Google Meet")]
    assert play((60, {"firefox.exe"}, [MEET])) == []               # the microphone is used by another browser
    teams = (4, "msedge.exe", "Rapat Mingguan | Microsoft Teams")
    assert play((30, {"msedge.exe"}, [teams])) == [(10, "Microsoft Teams")]


def test_voice_message_is_no_call():
    assert play((45, {"whatsapp.root.exe"}, []), (60, (), [])) == []
    assert play((300, {"whatsapp.root.exe"}, [])) == [(60, "WhatsApp")]


def test_webinar_without_microphone_is_noticed_by_its_window():
    webinar = (5, "Zoom.exe", "Zoom Webinar")
    assert play((60, (), [webinar]), (60, (), [ZOOM_HOME])) == [(0, "Zoom"), (90, "")]
    assert play((60, (), [ZOOM_HOME, (6, "slack.exe", "Slack | call-center | Acme")])) == []


def test_other_recorders_do_not_count():
    assert play((600, {"ucap.exe", "obs64.exe", "wispr flow.exe"}, [MAIL])) == []


def test_windows_tells_who_uses_the_microphone():
    assert all(name == name.lower() for name in calls.mic_users())  # the real call: no crash, also without microphone
