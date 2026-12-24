"""Execute the actual, Android-independent native reminder validation code."""
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "mobile/android/app/src/main/java/com/example/campusos_mobile/ReminderRecoveryPolicy.java"

class PlatformReminderR350(unittest.TestCase):
    @unittest.skipUnless(shutil.which("java"), "Java unavailable")
    def test_native_recovery_window_and_privacy_titles(self):
        java_test = '''
import com.example.campusos_mobile.ReminderRecoveryPolicy;
import static com.example.campusos_mobile.ReminderRecoveryPolicy.State.*;
public class ReminderRecoveryTest {
    static void eq(Object expected, Object actual) {
        if (!expected.equals(actual)) throw new AssertionError(expected + " != " + actual);
    }
    public static void main(String[] args) {
        long now = 900000000000L;
        long hour = 3600000L;
        eq(FUTURE, ReminderRecoveryPolicy.classify(now+1,now+hour,now,false));
        eq(FUTURE, ReminderRecoveryPolicy.classify(now+1,now+hour,now,true));
        eq(MISSED, ReminderRecoveryPolicy.classify(now-1,now+hour,now,true));
        eq(MISSED, ReminderRecoveryPolicy.classify(now,now+hour,now,true));
        eq(INVALID, ReminderRecoveryPolicy.classify(now-1,now+hour,now,false));
        eq(INVALID, ReminderRecoveryPolicy.classify(now-hour,now,now,true));
        eq(INVALID, ReminderRecoveryPolicy.classify(now+36*24*hour,now+36*24*hour+1,now,true));
        eq(INVALID, ReminderRecoveryPolicy.classify(now,now+4*hour,now,true));
        eq(INVALID, ReminderRecoveryPolicy.classify(0,now+hour,now,true));
        eq(INVALID, ReminderRecoveryPolicy.classify(now+1,Long.MAX_VALUE,now,true));
        eq("Lecture reminder", ReminderRecoveryPolicy.academicTitle("Lecture reminder 🎓"));
        eq("Lecture reminder", ReminderRecoveryPolicy.academicTitle("Lecture reminder"));
        eq("Exam reminder", ReminderRecoveryPolicy.academicTitle("Upcoming examination"));
        eq("Exam reminder", ReminderRecoveryPolicy.academicTitle("Exam reminder"));
        eq("Academic deadline reminder", ReminderRecoveryPolicy.academicTitle("Upcoming academic deadline 💜"));
        eq("Academic deadline reminder", ReminderRecoveryPolicy.academicTitle("Academic deadline reminder"));
        eq("Study plan reminder", ReminderRecoveryPolicy.academicTitle("Your study plan"));
        eq("Study plan reminder", ReminderRecoveryPolicy.academicTitle("Study plan reminder"));
        eq("Campus Walk reminder", ReminderRecoveryPolicy.academicTitle("private name or grade"));
        eq("Campus Walk reminder", ReminderRecoveryPolicy.academicTitle(null));
    }
}
'''
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "ReminderRecoveryTest.java"
            path.write_text(java_test, encoding="utf-8")
            if shutil.which("javac"):
                compiler = ["javac"]
            else:
                modules = subprocess.check_output(["java", "--list-modules"], text=True)
                if not any(line.startswith("jdk.compiler@") for line in modules.splitlines()):
                    self.skipTest("Java compiler module unavailable")
                compiler = ["java", "-m", "jdk.compiler/com.sun.tools.javac.Main"]
            subprocess.run(compiler + ["-encoding", "UTF-8", "-d", tmp, str(SOURCE), str(path)], check=True)
            subprocess.run(["java", "-cp", tmp, "ReminderRecoveryTest"], check=True)

if __name__ == "__main__":
    unittest.main()
