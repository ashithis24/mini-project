import unittest
from datetime import date, timedelta
from app import create_app, db
from app.models import User, Medicine, StorageLocation, Batch, Notification
from config import TestingConfig

class MediChainIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestingConfig)
        self.client = self.app.test_client()
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()

        # Seed initial user
        self.user = User(
            username='admin_tester',
            email='tester@medichain.org',
            full_name='Lead Admin',
            role='admin'
        )
        self.user.set_password('Admin@123')
        db.session.add(self.user)

        # Seed location
        self.loc = StorageLocation(
            room='Dispensary Room 1',
            rack='R-1',
            shelf='S-1',
            code='DISP-R1-S1',
            capacity=50
        )
        self.loc_dest = StorageLocation(
            room='Dispensary Room 1',
            rack='R-2',
            shelf='S-2',
            code='DISP-R2-S2',
            capacity=50
        )
        db.session.add_all([self.loc, self.loc_dest])
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def login(self):
        return self.client.post('/auth/login', data={
            'username': 'admin_tester',
            'password': 'Admin@123'
        }, follow_redirects=True)

    def test_full_user_and_inventory_flow(self):
        """Test complete user journey through all core modules."""
        # 1. Login
        res_login = self.login()
        self.assertEqual(res_login.status_code, 200)
        self.assertIn(b'Pharmacy Operations & Expiry Command Center', res_login.data)

        # 2. Add Medicine
        res_add_med = self.client.post('/inventory/add', data={
            'name': 'Metformin 850mg',
            'generic_name': 'Metformin HCl',
            'category': 'Antidiabetic',
            'manufacturer': 'Merck',
            'dosage_form': 'Tablet',
            'strength': '850 mg',
            'unit': 'Boxes',
            'reorder_level': 15,
            'description': 'Store below 30C'
        }, follow_redirects=True)
        self.assertEqual(res_add_med.status_code, 200)
        self.assertIn(b'Metformin 850mg', res_add_med.data)

        med = Medicine.query.filter_by(name='Metformin 850mg').first()
        self.assertIsNotNone(med)

        # 3. Add Batch
        today = date.today()
        res_add_batch = self.client.post(f'/inventory/{med.id}/add-batch', data={
            'batch_number': 'MET-850-B1',
            'quantity': 100,
            'purchase_price': '5.50',
            'selling_price': '9.00',
            'manufacturing_date': (today - timedelta(days=60)).strftime('%Y-%m-%d'),
            'expiry_date': (today + timedelta(days=200)).strftime('%Y-%m-%d'),
            'location_id': self.loc.id,
            'notes': 'Intake shipment batch 1'
        }, follow_redirects=True)
        self.assertEqual(res_add_batch.status_code, 200)
        self.assertIn(b'MET-850-B1', res_add_batch.data)

        batch = Batch.query.filter_by(batch_number='MET-850-B1').first()
        self.assertIsNotNone(batch)
        self.assertEqual(batch.quantity, 100)

        # 4. View Expiry Monitor
        res_monitor = self.client.get('/expiry/monitor')
        self.assertEqual(res_monitor.status_code, 200)
        self.assertIn(b'MET-850-B1', res_monitor.data)

        # 5. Stock Transfer between Racks
        res_transfer = self.client.post('/locations/transfer', data={
            'batch_id': batch.id,
            'to_location_id': self.loc_dest.id,
            'quantity': 30,
            'reason': 'Moving partial quantity to front shelf'
        }, follow_redirects=True)
        self.assertEqual(res_transfer.status_code, 200)

        # Check that original batch has 70 and destination has 30
        db.session.refresh(batch)
        self.assertEqual(batch.quantity, 70)
        new_batch = Batch.query.filter_by(location_id=self.loc_dest.id).first()
        self.assertIsNotNone(new_batch)
        self.assertEqual(new_batch.quantity, 30)

        # 6. Execute FEFO Dispense
        res_dispense = self.client.post('/movements/issue', data={
            'medicine_id': med.id,
            'quantity': 20,
            'reference_no': 'RX-INT-990',
            'reason': 'Patient outpatient dispense'
        }, follow_redirects=True)
        self.assertEqual(res_dispense.status_code, 200)
        self.assertIn(b'Successfully dispensed', res_dispense.data)

        # 7. Check Reports
        res_slow = self.client.get('/reports/slow-moving')
        self.assertEqual(res_slow.status_code, 200)

        res_wastage = self.client.get('/reports/wastage')
        self.assertEqual(res_wastage.status_code, 200)

        res_inv = self.client.get('/reports/inventory-summary')
        self.assertEqual(res_inv.status_code, 200)

        # 8. Export CSV
        res_csv = self.client.get('/reports/export-csv/inventory')
        self.assertEqual(res_csv.status_code, 200)
        self.assertTrue(res_csv.headers['Content-Type'].startswith('text/csv'))

if __name__ == '__main__':
    unittest.main()
