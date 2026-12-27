"""Local-only regression: no provider, media, billing or interactive confirmation."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'src')]
import produce_video
import m5_production as m5

class Boundary(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT / 'projects')
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name)
        (self.project/'project.yaml').write_text('id: local-avatar-regression\n', encoding='utf-8')
        (self.project/'receipts').mkdir()
        self.intent('no')
    def intent(self, value):
        (self.project/'receipts'/'production-intent.json').write_text(json.dumps({
            'schema':'contentops.production-intent/v1', 'avatar_intro':value, 'avatar_outro':'no',
            'answered_by':'Fixture Reviewer','opinion':'Only local synthetic regression',
        }), encoding='utf-8')
    def test_producer_explicit_opt_out_conflict_never_reaches_confirmation_or_cache(self):
        for kwargs in ({'avatar_provider':'minimax-h3'}, {'avatar_intro_video':self.project/'intro.mp4'},
                       {'avatar_generation_choice':'yes'}):
            with self.subTest(kwargs=kwargs), mock.patch.object(produce_video,'_guard_checkout'), \
                mock.patch.object(produce_video,'_prepare_brief_inputs',return_value={}), \
                mock.patch.object(produce_video,'_reusable',return_value=None) as cache, \
                mock.patch.object(m5,'confirm_avatar_generation',side_effect=m5.M5Blocked('MOCK CONFIRM REACHED')) as confirm, \
                mock.patch.object(m5,'has_reusable_avatar_pair',return_value=False), \
                mock.patch.object(m5,'build',side_effect=m5.M5Blocked('MOCK BUILD REACHED')) as build:
                with self.assertRaisesRegex(m5.M5Blocked,'AVATAR_OPT_OUT_CONFLICT'):
                    produce_video._produce_locked(self.project,**kwargs)
                confirm.assert_not_called(); cache.assert_not_called(); build.assert_not_called()
    def test_direct_build_explicit_opt_out_conflict_never_reaches_confirmation(self):
        for kwargs in ({'avatar_provider':'minimax-h3'}, {'avatar_intro_video':self.project/'intro.mp4'},
                       {'avatar_use_decision':True}):
            with self.subTest(kwargs=kwargs), mock.patch.object(m5,'_guard_checkout'), \
                mock.patch.object(m5,'confirm_avatar_generation',side_effect=m5.M5Blocked('MOCK CONFIRM REACHED')) as confirm, \
                mock.patch.object(m5,'has_reusable_avatar_pair',return_value=False), \
                mock.patch.object(m5,'stage_bundle',side_effect=m5.M5Blocked('MOCK BUNDLE REACHED')):
                with self.assertRaisesRegex(m5.M5Blocked,'AVATAR_OPT_OUT_CONFLICT'):
                    m5._build_locked(self.project,skip_compose=True,**kwargs)
                confirm.assert_not_called()
    def test_intent_change_invalidates_existing_auto_input_identity(self):
        before=produce_video._input_digest(self.project)
        self.intent('yes')
        self.assertNotEqual(before,produce_video._input_digest(self.project))
    def test_old_avatar_cache_is_not_reused_when_intent_says_no(self):
        stale={'state':'QC_PASSED','avatar_generation_consent':{'decision':'CONFIRMED'}}
        with mock.patch.object(produce_video,'_guard_checkout'), \
             mock.patch.object(produce_video,'_prepare_brief_inputs',return_value={}), \
             mock.patch.object(produce_video,'_reusable',return_value=stale), \
             mock.patch.object(m5,'confirm_avatar_generation') as confirm, \
             mock.patch.object(m5,'build',side_effect=m5.M5Blocked('MOCK BUILD REACHED')) as build:
            with self.assertRaisesRegex(m5.M5Blocked,'MOCK BUILD REACHED'):
                produce_video._produce_locked(self.project)
            confirm.assert_not_called()
            self.assertIs(build.call_args.kwargs['avatar_use_decision'],False)
    def test_direct_declared_opt_out_disables_dna_even_without_caller_flag(self):
        with mock.patch.object(m5,'_guard_checkout'), \
             mock.patch.object(m5,'_load_digital_presenter_profile',return_value={'provider':'minimax-h3'}), \
             mock.patch.object(m5,'confirm_avatar_generation') as confirm, \
             mock.patch.object(m5,'stage_bundle',side_effect=m5.M5Blocked('MOCK BUNDLE REACHED')):
            with self.assertRaisesRegex(m5.M5Blocked,'MOCK BUNDLE REACHED'):
                m5._build_locked(self.project,skip_compose=True)
            confirm.assert_not_called()
    def test_yes_and_unrecorded_still_require_existing_confirmation(self):
        for recorded in (True,False):
            if recorded: self.intent('yes')
            else: (self.project/'receipts'/'production-intent.json').unlink()
            with mock.patch.object(produce_video,'_guard_checkout'), \
                 mock.patch.object(produce_video,'_prepare_brief_inputs',return_value={}), \
                 mock.patch.object(produce_video,'_reusable',return_value=None), \
                 mock.patch.object(m5,'has_reusable_avatar_pair',return_value=False), \
                 mock.patch.object(m5,'confirm_avatar_generation',side_effect=m5.M5Blocked('MOCK CONFIRM REACHED')) as confirm:
                with self.assertRaisesRegex(m5.M5Blocked,'MOCK CONFIRM REACHED'):
                    produce_video._produce_locked(self.project,avatar_provider='minimax-h3')
                confirm.assert_called_once()
    def test_external_intent_link_is_refused_without_reading_target(self):
        with tempfile.TemporaryDirectory() as outside:
            target=Path(outside)/'synthetic.json'
            target.write_text('{"avatar_intro":"yes","avatar_outro":"yes"}',encoding='utf-8')
            intent=self.project/'receipts'/'production-intent.json'
            intent.unlink()
            try: intent.symlink_to(target)
            except OSError: self.skipTest('symbolic links unavailable')
            original=Path.read_text
            def no_external_read(path,*args,**kwargs):
                if path==intent or path==target: raise AssertionError('linked target read attempted')
                return original(path,*args,**kwargs)
            with mock.patch.object(Path,'read_text',no_external_read), \
                 mock.patch.object(produce_video,'_guard_checkout'), \
                 mock.patch.object(m5,'_guard_checkout'), \
                 mock.patch.object(m5,'confirm_avatar_generation') as confirm:
                for run in (lambda:produce_video._produce_locked(self.project),
                            lambda:m5._build_locked(self.project,skip_compose=True)):
                    with self.assertRaisesRegex(m5.M5Blocked,'AVATAR_INTENT_UNSAFE_PATH'):
                        run()
                confirm.assert_not_called()
if __name__=='__main__': unittest.main()
