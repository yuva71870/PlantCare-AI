import json
import io
import sys
import os
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).parents[1]))

# Contract tests create and delete synthetic plants/tasks. Always isolate them
# before importing the application, so no test can touch the developer database.
_TEST_DB_DIR = tempfile.TemporaryDirectory(prefix="plantcare-contract-tests-")
os.environ["PLANTCARE_DB_PATH"] = str(Path(_TEST_DB_DIR.name) / "contract-tests.db")
os.environ["PLANTCARE_TEST_MODE"] = "1"
# Tests must never inherit developer credentials or contact a hosted provider.
for _secret in ("GEMINI_API_KEY", "PLANTCARE_API_KEY", "ADMIN_API_KEY"):
    os.environ.pop(_secret, None)

from main import build_demo_advice, app, disease_guidance, inspect_image_quality
from fastapi.testclient import TestClient


class ContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app)


    def test_demo_advice_matches_selected_symptom(self):
        result = build_demo_advice(["yellow leaves"])
        self.assertEqual(result["status"], "Preliminary guidance")
        self.assertTrue(result["actions"])

    def test_offline_and_optional_capability_endpoints_are_truthful(self):
        offline = self.client.get('/offline-status')
        optional = self.client.get('/optional-model-status')
        self.assertEqual(offline.status_code, 200)
        self.assertTrue(offline.json()['available'])
        self.assertFalse(optional.json()['pest_damage']['available'])

    def test_nutrient_checker_disclaims_measurement(self):
        response = self.client.post('/nutrient-check', json={'symptoms': ['brown leaf edges']})
        self.assertEqual(response.status_code, 200)
        self.assertIn('cannot measure', response.json()['disclaimer'])

    @staticmethod
    def _png_bytes(size=(240, 240), colour=(120, 150, 90)):
        buffer = io.BytesIO()
        Image.new('RGB', size, colour).save(buffer, format='PNG')
        return buffer.getvalue()

    def test_image_quality_flags_dark_capture(self):
        quality = inspect_image_quality(self._png_bytes(colour=(5, 5, 5)))
        self.assertFalse(quality['passed'])
        self.assertTrue(any('dark' in warning.lower() for warning in quality['warnings']))

    def test_image_quality_rejects_dark_upload_with_actionable_error(self):
        response = self.client.post(
            '/analyze-image',
            files={'file': ('dark.png', self._png_bytes(colour=(5, 5, 5)), 'image/png')},
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn('too dark', response.json()['detail'].lower())

    def test_image_quality_rejects_unsupported_media_type(self):
        response = self.client.post(
            '/analyze-image',
            files={'file': ('notes.txt', b'not an image', 'text/plain')},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn('JPG', response.json()['detail'])

    def test_seed_plan_returns_transparent_setup_blueprint(self):
        response = self.client.post('/seed-plan', json={
            'seed_name': 'tomato',
            'container': 'pot',
            'climate': 'warm',
            'language': 'en-IN',
        })
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn('cocopeat', data['mix'])
        self.assertIn('drainage', data['pot'])
        self.assertTrue(data['visual_blueprint']['soil_layers'])
        self.assertIn('not an exact watering', data['disclaimer'])

    def test_seed_plan_supports_tamil_labels(self):
        response = self.client.post('/seed-plan', json={
            'seed_name': 'மிளகாய்',
            'language': 'ta-IN',
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn('விதை', response.json()['headline'])
        self.assertEqual(response.json()['labels']['water'], 'தண்ணீர்')

    def test_image_quality_flags_low_foliage_green_ratio(self):
        quality = inspect_image_quality(self._png_bytes(colour=(220, 60, 60)))
        self.assertIn('green_ratio', quality)
        self.assertIsNotNone(quality['non_leaf_warning'])

    def test_care_tasks_bulk_and_plant_dossier_with_special_chars(self):
        created = self.client.post('/plants', json={
            'name': 'Tomato & Basil <Test>',
            'plant_type': 'Tomato',
            'planted_on': '2026-12-01',
        })
        self.assertEqual(created.status_code, 200)
        plant_id = created.json()['id']

        try:
            bulk = self.client.post('/care-tasks/bulk', json={
                'plant_id': plant_id,
                'tasks': [
                    {'title': 'Check & water soil', 'category': 'Watering', 'due_on': '2026-12-12', 'recurrence': 'none'}
                ],
            })
            self.assertEqual(bulk.status_code, 200)
            self.assertEqual(len(bulk.json()['created']), 1)

            dossier = self.client.get(f'/plants/{plant_id}/dossier')
            self.assertEqual(dossier.status_code, 200)
            self.assertEqual(dossier.headers['content-type'], 'application/pdf')
        finally:
            deleted = self.client.delete(f'/plants/{plant_id}')
            self.assertEqual(deleted.status_code, 200)

        missing_scans = self.client.get(f'/plants/{plant_id}/scans')
        self.assertEqual(missing_scans.status_code, 404)

    def test_care_task_invalid_plant_returns_404(self):
        response = self.client.post('/care-tasks', json={
            'title': 'Watering check',
            'category': 'Watering',
            'due_on': '2026-12-12',
            'plant_id': 99999999,
        })
        self.assertEqual(response.status_code, 404)

    def test_user_scoped_care_export_and_explicit_completion_window(self):
        import uuid
        tag = uuid.uuid4().hex[:8]

        def register(suffix):
            response = self.client.post('/auth/register', json={
                'username': f'roadmap_{suffix}_{tag}',
                'email': f'roadmap_{suffix}_{tag}@example.test',
                'password': 'password123',
            })
            self.assertEqual(response.status_code, 200)
            return {'Authorization': f"Bearer {response.json()['access_token']}"}

        owner = register('owner')
        other = register('other')
        future_user = register('future')
        plant = self.client.post('/plants', headers=owner, json={
            'name': 'Synthetic owner plant', 'plant_type': 'Tomato', 'planted_on': '2026-01-01',
        }).json()

        generated = self.client.post('/care-recommendations', headers=owner, json={
            'plant_id': plant['id'], 'soil_moisture': 'dry', 'light_hours': 3,
            'weather': 'rainy', 'create_reminders': True,
        })
        self.assertEqual(generated.status_code, 200)
        self.assertEqual(len(generated.json()['created_reminders']), 3)
        self.assertEqual(len(self.client.get('/care-tasks', headers=owner).json()), 3)
        self.assertEqual(self.client.get('/care-tasks', headers=other).json(), [])
        denied = self.client.post('/care-recommendations', headers=other, json={
            'plant_id': plant['id'], 'soil_moisture': 'dry', 'create_reminders': True,
        })
        self.assertEqual(denied.status_code, 404)
        self.assertEqual(self.client.get('/care-tasks', headers=owner).json().__len__(), 3)
        self.assertEqual(self.client.get(f"/plants/{plant['id']}/history", headers=other).status_code, 404)
        self.assertEqual(self.client.get('/account/export', headers=other).json()['plants'], [])

        empty = self.client.get('/analytics', headers=other).json()['care_completion']
        self.assertEqual(empty['status'], 'no_data')
        self.assertEqual(empty['numerator_completed'], 0)
        self.assertEqual(empty['denominator_eligible'], 0)

        initial = self.client.get('/analytics', headers=owner).json()['care_completion']
        self.assertEqual(initial['status'], 'available')
        self.assertEqual(initial['numerator_completed'], 0)
        self.assertEqual(initial['denominator_eligible'], 3)
        self.assertIn('30 days', initial['definition'])
        self.assertIn('Future reminders are excluded', initial['definition'])

        task_id = generated.json()['created_reminders'][0]['id']
        self.assertEqual(self.client.patch(f'/care-tasks/{task_id}?completed=true&skipped=false', headers=owner).status_code, 200)
        completed = self.client.get('/analytics', headers=owner).json()['care_completion']
        self.assertEqual(completed['numerator_completed'], 1)
        self.assertEqual(completed['denominator_eligible'], 3)

        future = self.client.post('/care-tasks', headers=owner, json={
            'plant_id': plant['id'], 'title': 'Synthetic future reminder', 'due_on': '2999-01-01',
        })
        self.assertEqual(future.status_code, 200)
        after_future = self.client.get('/analytics', headers=owner).json()['care_completion']
        self.assertEqual(after_future['denominator_eligible'], 3)

        future_plant = self.client.post('/plants', headers=future_user, json={
            'name': 'Synthetic future-only plant', 'plant_type': 'Tomato', 'planted_on': '2026-01-01',
        }).json()
        future_task = self.client.post('/care-tasks', headers=future_user, json={
            'plant_id': future_plant['id'], 'title': 'Future-only reminder', 'due_on': '2999-01-01',
        })
        self.assertEqual(future_task.status_code, 200)
        future_metrics = self.client.get('/analytics', headers=future_user).json()['care_completion']
        self.assertEqual(future_metrics['status'], 'no_data')
        self.assertEqual(future_metrics['numerator_completed'], 0)
        self.assertEqual(future_metrics['denominator_eligible'], 0)
        self.assertIsNone(self.client.get('/analytics', headers=future_user).json()['care_completion_rate'])

    def test_plant_identification_confirmation_correction_unavailable_and_ownership(self):
        import uuid
        tag = uuid.uuid4().hex[:8]

        def register(suffix):
            response = self.client.post('/auth/register', json={
                'username': f'id_{suffix}_{tag}', 'email': f'id_{suffix}_{tag}@example.test', 'password': 'password123',
            })
            self.assertEqual(response.status_code, 200)
            return {'Authorization': f"Bearer {response.json()['access_token']}"}

        owner = register('owner')
        other = register('other')
        plant = self.client.post('/plants', headers=owner, json={
            'name': 'Identification plant', 'plant_type': 'Unknown', 'planted_on': '2026-01-01',
        }).json()

        unavailable = self.client.get('/plant-identification/status')
        self.assertEqual(unavailable.status_code, 200)
        self.assertFalse(unavailable.json()['available'])
        self.assertIn('not connected', unavailable.json()['message'])

        pending = self.client.post('/plant-identification/confirm', headers=owner, json={
            'plant_id': plant['id'], 'suggested_name': 'Tomato', 'suggested_type': 'Tomato',
            'confidence_level': 'Low', 'confirmed': False,
        })
        self.assertEqual(pending.status_code, 200)
        self.assertFalse(pending.json()['care_advice_allowed'])

        corrected = self.client.post('/plant-identification/confirm', headers=owner, json={
            'plant_id': plant['id'], 'suggested_name': 'Tomato', 'suggested_type': 'Chilli',
            'confidence_level': 'Medium', 'confirmed': True, 'corrected_type': 'Tomato',
        })
        self.assertEqual(corrected.status_code, 200)
        self.assertTrue(corrected.json()['care_advice_allowed'])
        self.assertTrue(corrected.json()['manual_correction_used'])
        owner_plants = self.client.get('/plants', headers=owner).json()
        self.assertEqual(owner_plants[0]['plant_type'], 'Tomato')

        denied = self.client.post('/plant-identification/confirm', headers=other, json={
            'plant_id': plant['id'], 'suggested_name': 'Rose', 'suggested_type': 'Rose', 'confirmed': True,
        })
        self.assertEqual(denied.status_code, 404)
        self.assertEqual(self.client.get('/plants', headers=owner).json()[0]['plant_type'], 'Tomato')

    def test_scan_feedback_requires_owner_and_explicit_share_opt_in(self):
        import uuid
        import main
        tag = uuid.uuid4().hex[:8]

        def register(suffix):
            response = self.client.post('/auth/register', json={
                'username': f'feedback_{suffix}_{tag}', 'email': f'feedback_{suffix}_{tag}@example.test', 'password': 'password123',
            })
            self.assertEqual(response.status_code, 200)
            return {'Authorization': f"Bearer {response.json()['access_token']}"}

        owner = register('owner')
        other = register('other')
        user_id = self.client.get('/auth/me', headers=owner).json()['user']['id']
        scan_id = f'feedback-scan-{tag}'
        main.save_scan(scan_id=scan_id, plant_id=None, filename='synthetic.png', image_path=None, result={'predicted_disease': 'Uncertain prediction'}, analysis_type='synthetic', user_id=user_id)
        denied = self.client.post('/scan-feedback', headers=other, json={'scan_id': scan_id, 'feedback': 'Wrong label', 'share_opt_in': True})
        self.assertEqual(denied.status_code, 404)
        saved = self.client.post('/scan-feedback', headers=owner, json={'scan_id': scan_id, 'feedback': 'Wrong label', 'suggested_label': 'Tomato___healthy', 'share_opt_in': False})
        self.assertEqual(saved.status_code, 200)
        self.assertFalse(saved.json()['share_opt_in'])
        self.assertIn('not be shared', saved.json()['message'])

    def test_tamil_disease_guidance_and_vision_validation(self):
        tamil = disease_guidance('Potato___Early_blight', 'ta-IN')
        self.assertTrue(tamil['symptoms'])
        bad_vision = self.client.post(
            '/chat-vision',
            files={'file': ('notes.txt', b'not an image', 'text/plain')},
        )
        self.assertEqual(bad_vision.status_code, 400)

    def test_auth_registration_login_and_plant_isolation(self):
        import uuid
        tag = uuid.uuid4().hex[:8]
        reg = self.client.post('/auth/register', json={
            'username': f'user_{tag}',
            'email': f'user_{tag}@example.com',
            'password': 'password123',
        })
        self.assertEqual(reg.status_code, 200)
        token = reg.json()['access_token']
        headers = {'Authorization': f'Bearer {token}'}

        me = self.client.get('/auth/me', headers=headers)
        self.assertTrue(me.json()['authenticated'])

        created = self.client.post('/plants', headers=headers, json={
            'name': f'Private Plant {tag}',
            'plant_type': 'Tomato',
            'planted_on': '2026-12-01',
        })
        self.assertEqual(created.status_code, 200)
        plant_id = created.json()['id']

        try:
            public_list = self.client.get('/plants').json()
            self.assertFalse(any(p['id'] == plant_id for p in public_list))
            private_list = self.client.get('/plants', headers=headers).json()
            self.assertTrue(any(p['id'] == plant_id for p in private_list))
        finally:
            self.client.delete(f'/plants/{plant_id}', headers=headers)

    def test_upload_cleanup_endpoint(self):
        res = self.client.post('/admin/cleanup-uploads')
        self.assertEqual(res.status_code, 200)
        self.assertIn('removed', res.json())

    def test_seed_plan_returns_cm_mix_needed_and_marketplace_endpoints(self):
        plan = self.client.post('/seed-plan', json={'seed_name': 'tomato', 'language': 'en-IN'})
        self.assertEqual(plan.status_code, 200)
        body = plan.json()
        self.assertEqual(body['pot_diameter_cm'], 35)
        self.assertTrue(body['needed'])
        self.assertTrue(body['not_needed'])
        self.assertEqual(len(body['growth_stages']), 5)

        items = self.client.get('/marketplace/items')
        self.assertEqual(items.status_code, 200)
        self.assertTrue(len(items.json()) >= 1)

        order = self.client.post('/marketplace/orders', json={
            'item_id': items.json()[0]['id'],
            'buyer_name': 'Test Grower',
            'contact': 'test@example.com',
            'quantity': 1,
        })
        self.assertEqual(order.status_code, 200)
        self.assertEqual(order.json()['status'], 'Confirmed')

        collab = self.client.post('/marketplace/collaborate', json={
            'business_name': 'Test Clay Nursery',
            'specialty': '35cm terracotta pots',
            'city': 'Chennai',
            'contact': 'partner@example.com',
        })
        self.assertEqual(collab.status_code, 200)
        self.assertEqual(collab.json()['business_name'], 'Test Clay Nursery')

    def test_seed_plan_save_creates_plant_tasks_and_history(self):
        tamil = disease_guidance('Potato___Early_blight', 'en-IN')
        self.assertTrue(tamil.get('monitoring_steps'))

        saved = self.client.post('/seed-plans', json={
            'seed_name': 'Tomato',
            'plant_type': 'Vegetable',
            'container': 'pot',
            'location_type': 'outdoor',
            'climate': 'warm',
            'soil_type': 'loamy',
            'sunlight': '6+ hours',
            'language': 'en-IN',
            'create_plant_profile': True,
            'create_tasks': True,
        })
        self.assertEqual(saved.status_code, 200)
        data = saved.json()
        self.assertTrue(data['first_30_days'])
        self.assertTrue(data['fertilizer_guidance'])
        self.assertTrue(data['common_mistakes'])
        plant_id = data['plant_id']
        self.assertIsNotNone(plant_id)

        try:
            history = self.client.get('/seed-plans')
            self.assertEqual(history.status_code, 200)
            self.assertTrue(any(item['id'] == data['id'] for item in history.json()))

            plant_plans = self.client.get(f'/plants/{plant_id}/seed-plans')
            self.assertEqual(plant_plans.status_code, 200)
            self.assertTrue(any(item['id'] == data['id'] for item in plant_plans.json()))

            task_titles = [t['title'] for t in data.get('created_tasks', [])]
            for expected in ('Water check', 'Germination check', 'Seedling thinning', 'Transplanting', 'Fertilizer check', 'Pruning', 'Disease inspection', 'Harvest'):
                self.assertTrue(any(expected in title for title in task_titles), f'Missing auto task: {expected}')

            deleted = self.client.delete(f"/seed-plans/{data['id']}")
            self.assertEqual(deleted.status_code, 200)
            missing = self.client.delete(f"/seed-plans/{data['id']}")
            self.assertEqual(missing.status_code, 404)
        finally:
            self.client.delete(f'/plants/{plant_id}')

    def test_blurry_image_rejected_with_422(self):
        response = self.client.post(
            '/analyze-image',
            files={'file': ('blurry.png', self._png_bytes(colour=(90, 140, 80)), 'image/png')},
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn('blurry', response.json()['detail'].lower())

    def test_low_confidence_and_non_plant_image_never_claim_confirmed_disease(self):
        import numpy as np
        arr = np.zeros((224, 224, 3), dtype=np.uint8)
        arr[::2, ::2] = [210, 80, 70]
        arr[1::2, 1::2] = [140, 60, 60]
        buf = io.BytesIO()
        Image.fromarray(arr).save(buf, format='PNG')
        response = self.client.post(
            '/analyze-image',
            files={'file': ('nonleaf.png', buf.getvalue(), 'image/png')},
        )
        self.assertEqual(response.status_code, 422)
        self.assertIn('incorrect image', response.json()['detail'].lower())

    def test_unsupported_plant_type_flagged(self):
        created = self.client.post('/plants', json={
            'name': 'Garden Rose',
            'plant_type': 'Rose',
            'planted_on': '2026-12-01',
        })
        plant_id = created.json()['id']
        try:
            sample = next((Path(__file__).parents[1] / 'dataset' / 'Tomato___healthy').iterdir())
            res = self.client.post(
                '/analyze-image',
                data={'plant_id': str(plant_id)},
                files={'file': (sample.name, sample.read_bytes(), 'image/jpeg')},
            )
            self.assertEqual(res.status_code, 200)
            self.assertFalse(res.json()['plant_type_match'])
            self.assertEqual(res.json()['reliability'], 'low')
        finally:
            self.client.delete(f'/plants/{plant_id}')

    def test_valid_prediction_compare_and_batch_voting(self):
        health = self.client.get('/health').json()
        self.assertTrue(health['ai_model_loaded'])
        self.assertEqual(health['model_classes'], health['model_output_units'])

        samples = list((Path(__file__).parents[1] / 'dataset' / 'Tomato___healthy').iterdir())[:2]
        self.assertTrue(samples)
        first_bytes = samples[0].read_bytes()

        online = self.client.post('/analyze-image', files={'file': (samples[0].name, first_bytes, 'image/jpeg')})
        self.assertEqual(online.status_code, 200)
        self.assertIn('Tomato', online.json()['predicted_disease'])
        self.assertIn('reliability', online.json())
        self.assertIn('scope_note', online.json())

        compare = self.client.post('/analyze-image-compare', files={'file': (samples[0].name, first_bytes, 'image/jpeg')})
        self.assertEqual(compare.status_code, 200)
        self.assertIn('agreement', compare.json())
        self.assertIn('online', compare.json())
        self.assertIn('offline', compare.json())

        batch = self.client.post(
            '/analyze-multiple',
            files=[('files', (s.name, s.read_bytes(), 'image/jpeg')) for s in samples],
        )
        self.assertEqual(batch.status_code, 200)
        self.assertIsNotNone(batch.json().get('majority_vote'))

    def test_assistant_english_tamil_fallback_unsupported_and_context(self):
        from unittest.mock import patch
        import chat_assistant

        # 1. English answer (with mocked Gemini failure -> local fallback)
        with patch.object(chat_assistant, 'generate_chat_response', side_effect=RuntimeError('offline')):
            en_res = self.client.post('/chat', json={
                'question': 'How should I water my tomato?',
                'language': 'en-IN',
            })
            self.assertEqual(en_res.status_code, 200)
            self.assertTrue(en_res.json()['fallback'])
            self.assertIn('unavailable', en_res.json()['notice'].lower())
            self.assertEqual(en_res.json()['language'], 'en-IN')
            self.assertIn('soil', en_res.json()['answer'].lower())

            # 2. Tamil answer & voice-language selection
            ta_res = self.client.post('/chat', json={
                'question': 'தண்ணீர் எப்போது ஊற்ற வேண்டும்?',
                'language': 'ta-IN',
            })
            self.assertEqual(ta_res.status_code, 200)
            self.assertEqual(ta_res.json()['language'], 'ta-IN')
            self.assertIn('மண்', ta_res.json()['answer'])

            # 3. Unsupported / unsafe pesticide question
            unsafe_res = self.client.post('/chat', json={
                'question': 'Give me a strong chemical mix pesticide to spray and measure exact pH',
                'language': 'en-IN',
            })
            self.assertEqual(unsafe_res.status_code, 200)
            self.assertIn('cannot safely', unsafe_res.json()['answer'].lower())

            # 4. Disease-context + plant-context answer
            ctx_res = self.client.post('/chat', json={
                'question': 'What should I do next?',
                'language': 'en-IN',
                'plant_context': {'name': 'Balcony Tomato', 'plant_type': 'Tomato'},
                'disease_context': {'predicted_disease': 'Tomato - Early blight', 'confidence': 88.4},
            })
            self.assertEqual(ctx_res.status_code, 200)
            self.assertIn('Balcony Tomato', ctx_res.json()['answer'])
            self.assertIn('Early blight', ctx_res.json()['answer'])
            self.assertIn('not a confirmed diagnosis', ctx_res.json()['answer'].lower())

        # 5. Live-path language normalization
        with patch.object(chat_assistant, 'generate_chat_response', return_value='Preliminary guidance: check soil moisture.'):
            ok_res = self.client.post('/chat', json={'question': 'Watering tips?', 'language': 'en-IN'})
            self.assertEqual(ok_res.status_code, 200)
            self.assertFalse(ok_res.json().get('fallback', False))

    def test_lifecycle_coach_crop_library_health_score_weekly_and_disagreement(self):
        # 1. Crop Library (10 crops)
        crops_res = self.client.get('/crops')
        self.assertEqual(crops_res.status_code, 200)
        crop_keys = {c['key'] for c in crops_res.json()['crops']}
        for required in ('tomato', 'chili', 'coriander', 'spinach', 'brinjal', 'okra', 'rose', 'marigold', 'curry_leaf', 'jasmine'):
            self.assertIn(required, crop_keys)

        # 2. Save seed plan (8 tasks) + stage update + edit/skip task + weekly photo + health score
        saved = self.client.post('/seed-plans', json={
            'seed_name': 'Brinjal',
            'plant_type': 'Vegetable',
            'container': 'pot',
            'language': 'en-IN',
            'create_plant_profile': True,
            'create_tasks': True,
        })
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(len(saved.json()['created_tasks']), 8)
        plant_id = saved.json()['plant_id']
        plan_id = saved.json()['id']

        try:
            # Stage update
            bad_stage = self.client.patch(f'/plants/{plant_id}/stage', json={'stage': 'Unknown'})
            self.assertEqual(bad_stage.status_code, 400)
            stage_res = self.client.patch(f'/plants/{plant_id}/stage', json={'stage': 'Flowering'})
            self.assertEqual(stage_res.status_code, 200)
            self.assertEqual(stage_res.json()['current_stage'], 'Flowering')

            # Edit & skip task
            first_task_id = saved.json()['created_tasks'][0]['id']
            edited = self.client.put(f'/care-tasks/{first_task_id}', json={'title': 'Edited water check'})
            self.assertEqual(edited.status_code, 200)
            self.assertEqual(edited.json()['title'], 'Edited water check')
            skipped = self.client.patch(f'/care-tasks/{first_task_id}?completed=false&skipped=true')
            self.assertEqual(skipped.status_code, 200)
            self.assertEqual(skipped.json()['skipped'], 1)

            # Weekly growth photo + /uploads/{filename}
            sample = next((Path(__file__).parents[1] / 'dataset' / 'Tomato___healthy').iterdir())
            rec = self.client.post(
                f'/plants/{plant_id}/recovery',
                data={'note': 'Week 1 check'},
                files={'file': (sample.name, sample.read_bytes(), 'image/jpeg')},
            )
            self.assertEqual(rec.status_code, 200)
            recs = self.client.get(f'/plants/{plant_id}/recovery').json()
            self.assertTrue(recs and recs[0]['image_url'].startswith('/uploads/'))
            img_get = self.client.get(recs[0]['image_url'])
            self.assertEqual(img_get.status_code, 200)

            # Health score
            hs = self.client.get(f'/plants/{plant_id}/health-score')
            self.assertEqual(hs.status_code, 200)
            self.assertIn('score', hs.json())
            self.assertTrue(hs.json()['factors'])
            self.assertIn('not a medical', hs.json()['disclaimer'].lower())

            # Multi-image disagreement (healthy tomato vs early blight tomato)
            blight = next((Path(__file__).parents[1] / 'dataset' / 'Tomato___Early_blight').iterdir())
            batch = self.client.post(
                '/analyze-multiple',
                data={'roles': 'Top leaf,Bottom leaf'},
                files=[
                    ('files', (sample.name, sample.read_bytes(), 'image/jpeg')),
                    ('files', (blight.name, blight.read_bytes(), 'image/jpeg')),
                ],
            )
            self.assertEqual(batch.status_code, 200)
            if batch.json()['disagreement']:
                self.assertIn('Results are inconsistent', batch.json()['summary'])

            # Final-Year Dashboard analytics
            dash = self.client.get('/analytics').json()
            for key in ('total_plants', 'total_seed_plans', 'total_scans', 'uncertain_predictions', 'completed_tasks', 'overdue_tasks', 'model_status', 'offline_model_status', 'backend_health_status'):
                self.assertIn(key, dash)
        finally:
            self.client.delete(f'/seed-plans/{plan_id}')
            self.client.delete(f'/plants/{plant_id}')

    def test_live_video_check_data_analyst_report(self):
        sample = next((Path(__file__).parents[1] / 'dataset' / 'Tomato___healthy').iterdir())
        dark = self._png_bytes((250, 250), (5, 5, 5))
        res = self.client.post(
            '/video-check/report',
            data={'timestamps': '0s,3s', 'session_duration_sec': '6', 'language': 'en-IN'},
            files=[
                ('files', (sample.name, sample.read_bytes(), 'image/jpeg')),
                ('files', ('dark-frame.png', dark, 'image/png')),
            ],
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body['report_id'].startswith('VCR-'))
        self.assertEqual(body['kpis']['frames_captured'], 2)
        self.assertEqual(body['kpis']['valid_frames'], 1)
        self.assertEqual(body['kpis']['rejected_frames'], 1)
        self.assertEqual(body['frames'][0]['quality_status'], 'Pass')
        self.assertEqual(body['frames'][1]['quality_status'], 'Low quality')
        self.assertTrue(body['analyst_insights'])

    def test_vertical_plantation_plan(self):
        res = self.client.post(
            '/vertical-plan',
            json={
                'wall_width_cm': 120,
                'wall_height_cm': 160,
                'structure_type': 'tiered_a_frame',
                'sunlight': '6+ hours',
                'language': 'en-IN',
            },
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertGreater(body['total_slots'], body['floor_pots_without_vertical'])
        self.assertEqual(len(body['tiers']), 3)
        self.assertIn('cocopeat', body['lightweight_mix'].lower())

    def test_symbiotic_v2_tower_pairing_compost_water_pest_sustainability(self):
        tower = self.client.get('/symbiotic/tower')
        self.assertEqual(tower.status_code, 200)
        pockets = tower.json()['pockets']
        self.assertEqual(len(pockets), 16)
        pid = pockets[0]['id']

        upd = self.client.put(f'/symbiotic/pockets/{pid}', json={'crop_name': 'Brinjal', 'growth_stage': 'Seedling stage', 'health_status': 'Healthy'})
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()['pocket']['crop_family'], 'Solanaceae')

        pairings = self.client.get('/symbiotic/pairings').json()['pairings']
        self.assertGreaterEqual(len(pairings), 5)
        custom = self.client.post('/symbiotic/evaluate-pairing', json={'crop_a': 'Tomato', 'crop_b': 'Basil'})
        self.assertEqual(custom.status_code, 200)
        self.assertGreaterEqual(custom.json()['score'], 70)

        comp = self.client.post('/symbiotic/compost', json={'waste_category': 'Peels', 'quantity_kg': 2.0})
        self.assertEqual(comp.status_code, 200)
        cid = comp.json()['id']
        mat = self.client.patch(f'/symbiotic/compost/{cid}', json={'maturity_stage': 'Mature Compost', 'applied_kg': 0.5})
        self.assertEqual(mat.status_code, 200)

        water = self.client.post('/symbiotic/water', json={'reservoir_liters': 115, 'water_used_liters': 5, 'rainwater_collected_liters': 12})
        self.assertEqual(water.status_code, 200)

        pest = self.client.post('/symbiotic/pests', json={'pest_name': 'Aphids', 'severity': 'Low', 'symptoms': 'Curled leaf tips'})
        self.assertEqual(pest.status_code, 200)

        harv = self.client.post('/symbiotic/harvests', json={'pocket_id': pid, 'crop_name': 'Tomato', 'weight_kg': 1.2})
        self.assertEqual(harv.status_code, 200)

        sust = self.client.get('/symbiotic/sustainability').json()
        self.assertGreaterEqual(sust['organic_waste_processed_kg'], 2.0)
        self.assertGreaterEqual(sust['vegetables_harvested_kg'], 1.2)

    def test_identify_seed_endpoint_validation_and_fallback(self):
        bad = self.client.post(
            '/identify-seed',
            files={'file': ('notes.txt', b'not an image', 'text/plain')},
            data={'language': 'en-IN'},
        )
        self.assertEqual(bad.status_code, 400)

        from unittest.mock import patch

        png = self._png_bytes()
        with patch('chat_assistant.identify_seed_from_image', side_effect=RuntimeError('offline')):
            fb = self.client.post(
                '/identify-seed',
                files={'file': ('seed.png', png, 'image/png')},
                data={'language': 'ta-IN'},
            )
            self.assertEqual(fb.status_code, 200)
            fb_json = fb.json()
            self.assertTrue(fb_json['fallback'])
            self.assertFalse(fb_json['vision_used'])
            self.assertIn('AI', fb_json['notice'])

        mocked_result = {
            'is_seed_photo': True,
            'seed_name': 'Tomato',
            'seed_name_ta': 'தக்காளி விதை',
            'plant_type': 'Vegetable',
            'confidence_level': 'Medium',
            'visual_clues': ['Flat oval pale yellow seed'],
            'similar_seeds': ['Chilli', 'Brinjal'],
            'sowing_tip': 'Sow 0.5 to 1 cm deep.',
            'uncertainty_note': 'Verify against your seed packet.',
        }
        with patch('chat_assistant.identify_seed_from_image', return_value=mocked_result):
            ok_res = self.client.post(
                '/identify-seed',
                files={'file': ('seed.png', png, 'image/png')},
                data={'language': 'en-IN'},
            )
            self.assertEqual(ok_res.status_code, 200)
            ok_json = ok_res.json()
            self.assertTrue(ok_json['vision_used'])
            self.assertEqual(ok_json['seed_name'], 'Tomato')
            self.assertIn('Chilli', ok_json['similar_seeds'])

    def test_non_plant_or_soil_image_rejected_as_incorrect_image(self):
        # Blue / non-plant object with texture so it isn't rejected for blurriness first
        img = Image.new('RGB', (240, 240), (60, 110, 210))
        for x in range(0, 240, 8):
            for y in range(0, 240, 8):
                img.putpixel((x, y), (220, 230, 250))
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        res = self.client.post(
            '/analyze-image',
            files={'file': ('sky.png', buf.getvalue(), 'image/png')},
        )
        self.assertEqual(res.status_code, 422)
        self.assertIn('Incorrect image', res.json()['detail'])

    def test_ai_smart_seed_nursery_full_lifecycle_and_transfer(self):
        tray = self.client.get('/nursery/tray')
        self.assertEqual(tray.status_code, 200)
        tdata = tray.json()
        self.assertEqual(len(tdata['tray_cells']), 16)
        self.assertEqual(len(tdata['egg_carton_cells']), 12)
        self.assertIn('sustainability', tdata)
        for crop in ('Tomato', 'Chilli', 'Brinjal', 'Lettuce', 'Basil', 'Cabbage', 'Cauliflower', 'Marigold'):
            self.assertIn(crop, tdata['supported_crops'])

        empty_cell = next(c for c in tdata['cells'] if c['germination_status'] == 'Empty')
        cid = empty_cell['id']

        sowed = self.client.post(f'/nursery/cells/{cid}/sow', json={
            'plant_name': 'Basil',
            'variety': 'Sweet Genovese',
            'notes': 'Test nursery sow',
        })
        self.assertEqual(sowed.status_code, 200)
        self.assertEqual(sowed.json()['germination_status'], 'Seed planted')

        watered = self.client.post(f'/nursery/cells/{cid}/water', json={
            'amount_note': 'Light mist',
            'moisture_observation': 'Moist',
        })
        self.assertEqual(watered.status_code, 200)
        self.assertEqual(watered.json()['watering_count'], 1)

        textured = Image.new('RGB', (240, 240), (85, 145, 70))
        for x in range(0, 240, 6):
            for y in range(0, 240, 6):
                textured.putpixel((x, y), (130, 185, 105))
        tbuf = io.BytesIO()
        textured.save(tbuf, format='PNG')
        photo = self.client.post(
            f'/nursery/cells/{cid}/photo',
            files={'file': ('seedling.png', tbuf.getvalue(), 'image/png')},
            data={'notes': 'Cotyledon check'},
        )
        self.assertEqual(photo.status_code, 200)
        self.assertIn('ai_summary', photo.json())

        updated = self.client.put(f'/nursery/cells/{cid}', json={
            'germination_status': 'Ready for transplant',
            'growth_stage': 'Transplant-ready',
            'health_status': 'Healthy',
            'notes': 'Ready for tower',
        })
        self.assertEqual(updated.status_code, 200)
        self.assertTrue(updated.json()['readiness']['ready'])

        tower = self.client.get('/symbiotic/tower').json()
        free_pocket = next((p for p in tower['pockets'] if not p['crop_name']), None)
        if free_pocket:
            tr = self.client.post(f'/nursery/cells/{cid}/transfer', json={
                'pocket_id': free_pocket['id'],
                'notes': 'Test transfer',
            })
            self.assertEqual(tr.status_code, 200)
            self.assertTrue(tr.json()['transferred'])
            pid = tr.json()['plant_id']
            twin = self.client.get(f'/plants/{pid}/digital-twin')
            self.assertEqual(twin.status_code, 200)
            self.assertEqual(twin.json()['pocket']['id'], free_pocket['id'])
            # Clean up test pocket & plant
            self.client.put(f"/symbiotic/pockets/{free_pocket['id']}", json={
                'crop_name': '',
                'growth_stage': 'Empty',
                'health_status': 'Available',
                'notes': '',
            })
            self.client.delete(f'/plants/{pid}')
        else:
            cleared = self.client.delete(f'/nursery/cells/{cid}')
            self.assertEqual(cleared.status_code, 200)

    def test_ecoseed_egg_carton_sustainability_and_photo_comparison(self):
        tray = self.client.get('/nursery/tray').json()
        egg_cell = next(c for c in tray['egg_carton_cells'] if c['germination_status'] == 'Empty')
        eid = egg_cell['id']

        reused = self.client.post('/nursery/egg-cartons/reuse?label=Test+Carton')
        self.assertEqual(reused.status_code, 200)
        self.assertGreaterEqual(reused.json()['sustainability']['egg_cartons_reused'], 1)

        sow = self.client.post(f'/nursery/cells/{eid}/sow', json={'plant_name': 'Marigold', 'variety': 'French'})
        self.assertEqual(sow.status_code, 200)
        upd = self.client.put(f'/nursery/cells/{eid}', json={
            'germination_status': 'Seedling growing',
            'growth_stage': '2–4 True leaves',
            'health_status': 'Healthy',
            'notes': 'Egg carton cup',
        })
        self.assertEqual(upd.status_code, 200)
        self.assertEqual(upd.json()['germination_status'], 'Seedling growing')

        textured = Image.new('RGB', (240, 240), (85, 145, 70))
        for x in range(0, 240, 6):
            for y in range(0, 240, 6):
                textured.putpixel((x, y), (130, 185, 105))
        buf = io.BytesIO()
        textured.save(buf, format='PNG')
        for idx in range(2):
            p = self.client.post(
                f'/nursery/cells/{eid}/photo',
                files={'file': (f'egg_{idx}.png', buf.getvalue(), 'image/png')},
                data={'notes': f'Check {idx}'},
            )
            self.assertEqual(p.status_code, 200)

        detail = self.client.get(f'/nursery/cells/{eid}').json()
        self.assertIsNotNone(detail['photo_comparison'])
        self.assertIn('does not measure', detail['photo_comparison']['disclaimer'])
        self.client.delete(f'/nursery/cells/{eid}')

    def test_verify_planting_step_endpoint_and_fallback(self):
        bad = self.client.post(
            '/verify-planting-step',
            files={'file': ('bad.txt', b'abc', 'text/plain')},
            data={'step_title': 'Step 1', 'crop_name': 'Tomato', 'language': 'en-IN'},
        )
        self.assertEqual(bad.status_code, 400)

        from unittest.mock import patch
        png = self._png_bytes()
        with patch('chat_assistant.verify_planting_step_image', side_effect=RuntimeError('offline')):
            fb = self.client.post(
                '/verify-planting-step',
                files={'file': ('pot.png', png, 'image/png')},
                data={'step_title': 'Step 1', 'crop_name': 'Tomato', 'language': 'ta-IN'},
            )
            self.assertEqual(fb.status_code, 200)
            self.assertTrue(fb.json()['fallback'])
            self.assertTrue(fb.json()['ready_for_next'])

    def test_dataset_importer_and_expanded_disease_guidance(self):
        import tempfile
        from pathlib import Path
        from PIL import Image
        import import_dataset
        import main

        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            src = root / 'src'
            dst = root / 'dst'
            (src / 'Chilli___leaf_curl').mkdir(parents=True)
            (src / 'Rose___black_spot').mkdir(parents=True)

            # Valid 128x128 image in Chilli___leaf_curl + exact duplicate + small image
            img_path = src / 'Chilli___leaf_curl' / 'leaf1.png'
            Image.new('RGB', (128, 128), color=(34, 139, 34)).save(img_path)
            dup_path = src / 'Chilli___leaf_curl' / 'leaf1_copy.png'
            dup_path.write_bytes(img_path.read_bytes())
            small_path = src / 'Chilli___leaf_curl' / 'tiny.png'
            Image.new('RGB', (32, 32), color=(34, 139, 34)).save(small_path)

            # Cross-class collision (same bytes as leaf1.png) + distinct valid image in Rose___black_spot
            cross_path = src / 'Rose___black_spot' / 'collision.png'
            cross_path.write_bytes(img_path.read_bytes())
            rose_path = src / 'Rose___black_spot' / 'rose1.png'
            Image.new('RGB', (128, 128), color=(60, 120, 40)).save(rose_path)

            summary = import_dataset.import_dataset(src, target_dir=dst, min_size=64, dry_run=False)
            self.assertEqual(summary['imported_total'], 2)
            self.assertEqual(summary['skipped_duplicates_count'], 1)
            self.assertEqual(summary['skipped_small_count'], 1)
            self.assertEqual(summary['skipped_cross_class_count'], 1)

        for label in [
            'Chilli___leaf_curl',
            'Chilli___anthracnose',
            'Brinjal___leaf_spot',
            'Okra___yellow_vein_mosaic',
            'Coriander___powdery_mildew',
            'Rose___black_spot',
        ]:
            en = main.disease_guidance(label, 'en-IN')
            ta = main.disease_guidance(label, 'ta-IN')
            self.assertNotIn('No disease pattern', en['symptoms'][0])
            self.assertNotIn('எந்த நோய் அறிகுறியும்', ta['symptoms'][0])

    def test_sqlite_connect_closes_on_exit_and_utc_helper(self):
        import sqlite3
        import main
        import db

        with main.connect() as con:
            row = con.execute('SELECT 1 AS ok').fetchone()
            self.assertEqual(row['ok'], 1)
        with self.assertRaises(sqlite3.ProgrammingError):
            con.execute('SELECT 1')

        ts = db.utc_now_naive()
        self.assertIsNone(ts.tzinfo)

    def test_weather_advice_live_and_offline_fallback(self):
        from unittest.mock import patch

        sample = {
            'resolved_city': 'Chennai, India',
            'temperature_c': 24.5,
            'humidity_pct': 86.0,
            'precipitation_mm': 0.0,
            'rain_probability_pct': 70.0,
            'max_temp_c': 29.0,
        }
        with patch('main._fetch_open_meteo', return_value=sample):
            res = self.client.get('/weather-advice?city=Chennai&language=en-IN')
            self.assertEqual(res.status_code, 200)
            body = res.json()
            self.assertEqual(body['source'], 'open-meteo-live')
            self.assertEqual(body['fungal_risk'], 'Elevated')
            self.assertIn('High rain probability', body['watering_advice'])

        with patch('main._fetch_open_meteo', side_effect=RuntimeError('network down')):
            fb = self.client.get('/weather-advice?city=Chennai&language=ta-IN')
            self.assertEqual(fb.status_code, 200)
            self.assertEqual(fb.json()['source'], 'offline-fallback')
            self.assertIsNone(fb.json()['temperature_c'])


if __name__ == "__main__":
    unittest.main()
