import unittest
from app.process_motion_policy import required_mode,enforce_motion,enforce_compiled,schema_for
class MotionPolicyTests(unittest.TestCase):
    def test_reject_static_when_animation_requested(self):
        with self.assertRaisesRegex(ValueError,"Animation is required"):
            enforce_motion({"decision":"static"},True)
    def test_static_control_remains_allowed(self):
        enforce_motion({"decision":"static"},False)
        enforce_compiled({"phases":[{}]},{"decision":"static"},False)
    def test_scene_allowed(self):
        enforce_motion({"decision":"scene"},True)
        enforce_compiled({"phases":[{}]*81},{"decision":"scene"},True)
    def test_reject_short_timeline(self):
        with self.assertRaises(ValueError):
            enforce_compiled({"phases":[{}]},{"decision":"scene"},True)
    def test_schema_isolated(self):
        s={"decision":"scene or static"}
        self.assertEqual(schema_for(s,True)["decision"],"scene")
        self.assertEqual(schema_for(s,False),s)
        self.assertEqual(s["decision"],"scene or static")
    def test_invalid_mode(self):
        with self.assertRaises(ValueError):required_mode("maybe")
        self.assertTrue(required_mode("1"))
        self.assertFalse(required_mode("0"))
if __name__=="__main__":unittest.main()
