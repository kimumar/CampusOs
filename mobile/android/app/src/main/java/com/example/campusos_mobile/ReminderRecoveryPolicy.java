package com.example.campusos_mobile;

/** Pure validation for the existing local reminder schedule. */
public final class ReminderRecoveryPolicy {
    private static final long MAX_HORIZON_MS = 35L * 24 * 60 * 60 * 1000;
    private static final long MAX_VALID_MS = 3L * 60 * 60 * 1000;
    private ReminderRecoveryPolicy() {}
    public enum State { INVALID, FUTURE, MISSED }

    public static State classify(long at, long expires, long now, boolean restoring) {
        if (at <= 0 || expires <= at || expires - at > MAX_VALID_MS ||
            expires <= now || (at > now && at - now > MAX_HORIZON_MS)) return State.INVALID;
        if (at > now) return State.FUTURE;
        return restoring ? State.MISSED : State.INVALID;
    }

    public static String academicTitle(String title) {
        if (title == null) return "Campus Walk reminder";
        switch (title) {
            case "Lecture reminder 🎓":
            case "Lecture reminder": return "Lecture reminder";
            case "Upcoming examination":
            case "Exam reminder": return "Exam reminder";
            case "Upcoming academic deadline 💜":
            case "Academic deadline reminder": return "Academic deadline reminder";
            case "Your study plan":
            case "Study plan reminder": return "Study plan reminder";
            default: return "Campus Walk reminder";
        }
    }
}
