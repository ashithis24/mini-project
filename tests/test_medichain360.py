import unittest
from datetime import date, datetime, timedelta
from app import create_app, db
from app.models import User, Medicine, Batch, StorageLocation, StockMovement, Notification, StaffAction
from app.services.expiry_service import calculate_expiry_status, run_daily_expiry_check, get_expiry_summary
from app.services.fefo_service import get_fefo_recommendations, execute_fefo_dispense, FEFOException
from app.services.slow_moving_service import detect_slow_moving_stock, get_slow_moving_summary
from config import TestingConfig

class MediChain360TestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestingConfig)
        self.client = self.app.test_client()
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()

        # Create test user
        self.user = User(
            username='test_pharmacist',
            email='test@medichain.org',
            full_name='Test Pharmacist',
            role='pharmacist'
        )
        self.user.set_password('testpass123')
        db.session.add(self.user)

        # Create test locations
        self.loc1 = StorageLocation(
            room='Main Pharmacy',
            rack='R-01',
            shelf='S-01',
            code='MAIN-R01-S01',
            capacity=50
        )
        self.loc2 = StorageLocation(
            room='Quarantine Secure',
            rack='Q-01',
            shelf='S-01',
            code='QUAR-Q01-S01',
            capacity=20
        )
        db.session.add_all([self.loc1, self.loc2])
        db.session.commit()

        # Create test medicine
        self.medicine = Medicine(
            name='Amoxicillin 500mg',
            generic_name='Amoxicillin',
            category='Antibiotics',
            manufacturer='GSK',
            dosage_form='Capsule',
            strength='500 mg',
            unit='Capsules',
            reorder_level=20
        )
        db.session.add(self.medicine)
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def test_user_authentication(self):
        """Verify password hashing and credential checks."""
        self.assertTrue(self.user.check_password('testpass123'))
        self.assertFalse(self.user.check_password('wrongpass'))

    def test_expiry_status_classification(self):
        """Verify RED, YELLOW, AMBER, GREEN colour code rules based on current date."""
        today = date.today()

        # RED: Expired
        res_red = calculate_expiry_status(today - timedelta(days=5))
        self.assertEqual(res_red['status'], 'red')

        # YELLOW: <= 120 days (4 months)
        res_yellow = calculate_expiry_status(today + timedelta(days=60))
        self.assertEqual(res_yellow['status'], 'yellow')

        # AMBER: 121 to 180 days (4-6 months)
        res_amber = calculate_expiry_status(today + timedelta(days=150))
        self.assertEqual(res_amber['status'], 'amber')

        # GREEN: > 180 days (> 6 months)
        res_green = calculate_expiry_status(today + timedelta(days=250))
        self.assertEqual(res_green['status'], 'green')

    def test_fefo_allocation_and_issuance(self):
        """
        Verify that FEFO prioritizes batches with earliest valid expiry,
        and strictly blocks expired batches from being dispensed.
        """
        today = date.today()

        # Batch 1: Expired (RED) - Should be blocked
        b_expired = Batch(
            medicine_id=self.medicine.id,
            batch_number='BAT-EXPIRED',
            quantity=50,
            initial_quantity=50,
            manufacturing_date=today - timedelta(days=400),
            expiry_date=today - timedelta(days=10),
            location_id=self.loc1.id,
            status='active'
        )

        # Batch 2: Near Expiry (YELLOW - 30 days) - Should be picked FIRST
        b_near = Batch(
            medicine_id=self.medicine.id,
            batch_number='BAT-NEAR',
            quantity=20,
            initial_quantity=20,
            manufacturing_date=today - timedelta(days=300),
            expiry_date=today + timedelta(days=30),
            location_id=self.loc1.id,
            status='active'
        )

        # Batch 3: Healthy (GREEN - 300 days) - Should be picked SECOND
        b_healthy = Batch(
            medicine_id=self.medicine.id,
            batch_number='BAT-HEALTHY',
            quantity=40,
            initial_quantity=40,
            manufacturing_date=today - timedelta(days=50),
            expiry_date=today + timedelta(days=300),
            location_id=self.loc1.id,
            status='active'
        )

        db.session.add_all([b_expired, b_near, b_healthy])
        db.session.commit()

        # 1. Test FEFO recommendation
        plan = get_fefo_recommendations(self.medicine.id, requested_qty=25)
        self.assertEqual(plan['total_usable_stock'], 60)  # 20 + 40 (50 expired is excluded)
        self.assertEqual(len(plan['blocked_batches']), 1)
        self.assertEqual(plan['blocked_batches'][0]['batch_number'], 'BAT-EXPIRED')

        # Batch 2 should take 20 units, Batch 3 should take 5 units
        self.assertEqual(plan['allocation_plan'][0]['batch_number'], 'BAT-NEAR')
        self.assertEqual(plan['allocation_plan'][0]['take_qty'], 20)
        self.assertEqual(plan['allocation_plan'][1]['batch_number'], 'BAT-HEALTHY')
        self.assertEqual(plan['allocation_plan'][1]['take_qty'], 5)

        # 2. Execute FEFO Dispense
        result = execute_fefo_dispense(
            medicine_id=self.medicine.id,
            requested_qty=25,
            user_id=self.user.id,
            reference_no='RX-TEST-001',
            reason='Clinical Trial Dispense'
        )
        self.assertTrue(result['success'])
        self.assertEqual(result['total_dispensed'], 25)

        # Check updated quantities in database
        b_near_updated = Batch.query.get(b_near.id)
        b_healthy_updated = Batch.query.get(b_healthy.id)
        b_expired_updated = Batch.query.get(b_expired.id)

        self.assertEqual(b_near_updated.quantity, 0)
        self.assertEqual(b_near_updated.status, 'depleted')
        self.assertEqual(b_healthy_updated.quantity, 35)
        self.assertEqual(b_expired_updated.quantity, 50)  # Untouched

        # Check movement history records
        movements = StockMovement.query.filter_by(reference_no='RX-TEST-001').all()
        self.assertEqual(len(movements), 2)

    def test_strict_lock_prevents_expired_stock_dispensing(self):
        """Attempting to dispense when only expired stock exists must raise FEFOException."""
        today = date.today()
        b_expired = Batch(
            medicine_id=self.medicine.id,
            batch_number='BAT-ONLY-EXPIRED',
            quantity=100,
            initial_quantity=100,
            manufacturing_date=today - timedelta(days=500),
            expiry_date=today - timedelta(days=30),
            location_id=self.loc1.id,
            status='active'
        )
        db.session.add(b_expired)
        db.session.commit()

        with self.assertRaises(FEFOException):
            execute_fefo_dispense(
                medicine_id=self.medicine.id,
                requested_qty=10,
                user_id=self.user.id
            )

    def test_stock_transfer_between_racks(self):
        """Verify stock relocation between physical racks updates location and logs movement."""
        today = date.today()
        batch = Batch(
            medicine_id=self.medicine.id,
            batch_number='BAT-TRF-01',
            quantity=30,
            initial_quantity=30,
            manufacturing_date=today - timedelta(days=100),
            expiry_date=today + timedelta(days=200),
            location_id=self.loc1.id,
            status='active'
        )
        db.session.add(batch)
        db.session.commit()

        # Simulate Transfer to loc2 (Quarantine)
        old_loc = batch.location_id
        batch.location_id = self.loc2.id

        movement = StockMovement(
            batch_id=batch.id,
            movement_type='transferred',
            quantity=30,
            from_location_id=old_loc,
            to_location_id=self.loc2.id,
            reference_no='TRF-TEST-01',
            reason='Relocating to quarantine',
            user_id=self.user.id
        )
        db.session.add(movement)
        db.session.commit()

        # Verify batch is now in loc2
        b = Batch.query.get(batch.id)
        self.assertEqual(b.location_id, self.loc2.id)
        self.assertEqual(b.location.code, 'QUAR-Q01-S01')

    def test_expiry_notification_generation_with_location(self):
        """Verify daily expiry scan generates notifications with exact storage location."""
        today = date.today()
        b_exp = Batch(
            medicine_id=self.medicine.id,
            batch_number='BAT-NOTIF-EXP',
            quantity=15,
            initial_quantity=15,
            manufacturing_date=today - timedelta(days=400),
            expiry_date=today - timedelta(days=5),
            location_id=self.loc1.id,
            status='active'
        )
        db.session.add(b_exp)
        db.session.commit()

        new_alerts = run_daily_expiry_check(user_id=self.user.id)
        self.assertGreaterEqual(new_alerts, 1)

        notif = Notification.query.filter_by(batch_id=b_exp.id).first()
        self.assertIsNotNone(notif)
        self.assertIn('MAIN-R01-S01', notif.message)
        self.assertEqual(notif.severity, 'critical')

    def test_slow_moving_detection(self):
        """Verify slow-moving stock identification for items with no movements for 60+ days."""
        today = date.today()
        b_slow = Batch(
            medicine_id=self.medicine.id,
            batch_number='BAT-SLOW-60',
            quantity=75,
            initial_quantity=75,
            manufacturing_date=today - timedelta(days=200),
            expiry_date=today + timedelta(days=100),  # Nearing expiry -> Critical risk
            location_id=self.loc1.id,
            status='active',
            created_at=datetime.utcnow() - timedelta(days=90)
        )
        db.session.add(b_slow)
        db.session.commit()

        summary = get_slow_moving_summary(inactivity_days=60)
        self.assertGreaterEqual(summary['total_items'], 1)
        found = any(item['batch_number'] == 'BAT-SLOW-60' for item in summary['items'])
        self.assertTrue(found)

if __name__ == '__main__':
    unittest.main()
