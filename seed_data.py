from datetime import date, datetime, timedelta
from app import create_app
from app.models import db, User, StorageLocation, Medicine, Batch, StockMovement, Notification, StaffAction
from app.services.expiry_service import run_daily_expiry_check

def seed_database():
    app = create_app()

    with app.app_context():
        print("Dropping existing tables and creating fresh schema...")
        db.drop_all()
        db.create_all()

        print("1. Seeding Staff Users...")
        admin = User(
            username='admin',
            email='admin@medichain360.org',
            full_name='Dr. Sarah Jenkins',
            role='admin'
        )
        admin.set_password('admin123')

        pharmacist = User(
            username='pharmacist',
            email='pharma@medichain360.org',
            full_name='Alex Rivera, PharmD',
            role='pharmacist'
        )
        pharmacist.set_password('pharma123')

        inventory_lead = User(
            username='inventory',
            email='inv@medichain360.org',
            full_name='Marcus Chen',
            role='inventory_manager'
        )
        inventory_lead.set_password('inv123')

        db.session.add_all([admin, pharmacist, inventory_lead])
        db.session.commit()

        print("2. Seeding Physical Storage Locations (Rooms, Racks, Shelves)...")
        locations = [
            StorageLocation(room='Main Pharmacy', rack='A1', shelf='S1', code='MAIN-A1-S1', description='Fast-dispense antibiotics and respiratory drugs', capacity=40),
            StorageLocation(room='Main Pharmacy', rack='A1', shelf='S2', code='MAIN-A1-S2', description='Analgesics and fever management', capacity=40),
            StorageLocation(room='Main Pharmacy', rack='B2', shelf='S1', code='MAIN-B2-S1', description='Cardiovascular & antidiabetic maintenance medications', capacity=50),
            StorageLocation(room='Cold Storage Room A', rack='C1', shelf='S1', code='COLD-C1-S1', description='Refrigerated (2°C to 8°C) biologics and insulin', capacity=30),
            StorageLocation(room='Cold Storage Room A', rack='C1', shelf='S2', code='COLD-C1-S2', description='Refrigerated vaccines and reconstitutable injectables', capacity=30),
            StorageLocation(room='Inpatient Dispensary', rack='D1', shelf='S1', code='INP-D1-S1', description='Ward emergency and IV medication cart', capacity=35),
            StorageLocation(room='Quarantine Secure Room', rack='Q1', shelf='S1', code='QUAR-Q1-S1', description='Designated isolation shelf for expired / recalled stock', capacity=60),
        ]
        db.session.add_all(locations)
        db.session.commit()

        loc_map = {loc.code: loc.id for loc in locations}

        print("3. Seeding Pharmaceutical Medicines...")
        medicines = [
            # Antibiotics
            Medicine(
                name='Augmentin 625mg',
                generic_name='Amoxicillin + Clavulanic Acid',
                category='Antibiotics',
                manufacturer='GlaxoSmithKline',
                dosage_form='Tablet',
                strength='625 mg',
                unit='Strips',
                reorder_level=30,
                description='Broad-spectrum antibiotic. Store in a cool dry place below 25°C.'
            ),
            Medicine(
                name='Azithromycin 500mg',
                generic_name='Azithromycin Dihydrate',
                category='Antibiotics',
                manufacturer='Pfizer',
                dosage_form='Tablet',
                strength='500 mg',
                unit='Strips',
                reorder_level=25,
                description='Macrolide antibiotic for upper and lower respiratory infections.'
            ),
            Medicine(
                name='Ceftriaxone 1g IV',
                generic_name='Ceftriaxone Sodium',
                category='Antibiotics',
                manufacturer='Roche Pharma',
                dosage_form='Injection',
                strength='1 g',
                unit='Vials',
                reorder_level=15,
                description='Third-generation cephalosporin injectable. Reconstitute before IV push.'
            ),

            # Cardiovascular
            Medicine(
                name='Lipitor 20mg',
                generic_name='Atorvastatin Calcium',
                category='Cardiovascular',
                manufacturer='Pfizer',
                dosage_form='Tablet',
                strength='20 mg',
                unit='Boxes',
                reorder_level=20,
                description='HMG-CoA reductase inhibitor for hypercholesterolemia.'
            ),
            Medicine(
                name='Norvasc 5mg',
                generic_name='Amlodipine Besylate',
                category='Cardiovascular',
                manufacturer='Viatris',
                dosage_form='Tablet',
                strength='5 mg',
                unit='Strips',
                reorder_level=20,
                description='Dihydropyridine calcium channel blocker for hypertension.'
            ),

            # Antidiabetic
            Medicine(
                name='Glucophage 500mg',
                generic_name='Metformin Hydrochloride',
                category='Antidiabetic',
                manufacturer='Merck Serono',
                dosage_form='Tablet',
                strength='500 mg',
                unit='Boxes',
                reorder_level=40,
                description='First-line biguanide antihyperglycemic agent for Type 2 Diabetes.'
            ),
            Medicine(
                name='Humulin R (100 IU/ml)',
                generic_name='Human Regular Insulin',
                category='Antidiabetic',
                manufacturer='Eli Lilly',
                dosage_form='Vial',
                strength='100 IU/ml (10ml)',
                unit='Vials',
                reorder_level=12,
                description='Short-acting regular insulin. Strict cold chain: 2°C to 8°C.'
            ),

            # Analgesics
            Medicine(
                name='Panadol Extra 500mg',
                generic_name='Paracetamol + Caffeine',
                category='Analgesics & Antipyretics',
                manufacturer='Haleon Healthcare',
                dosage_form='Tablet',
                strength='500 mg / 65 mg',
                unit='Strips',
                reorder_level=50,
                description='Pain relief and antipyretic.'
            ),
            Medicine(
                name='Brufen 400mg',
                generic_name='Ibuprofen',
                category='Analgesics & Antipyretics',
                manufacturer='Abbott Laboratories',
                dosage_form='Tablet',
                strength='400 mg',
                unit='Strips',
                reorder_level=25,
                description='Nonsteroidal anti-inflammatory drug (NSAID).'
            ),

            # Respiratory
            Medicine(
                name='Ventolin HFA Inhaler',
                generic_name='Salbutamol Sulfate',
                category='Respiratory',
                manufacturer='GlaxoSmithKline',
                dosage_form='Inhaler',
                strength='100 mcg/actuation',
                unit='Bottles',
                reorder_level=15,
                description='Fast-acting bronchodilator for asthma and bronchospasm.'
            ),

            # Gastrointestinal
            Medicine(
                name='Pantocid 40mg',
                generic_name='Pantoprazole Sodium',
                category='Gastrointestinal',
                manufacturer='Sun Pharma',
                dosage_form='Tablet',
                strength='40 mg',
                unit='Strips',
                reorder_level=30,
                description='Proton pump inhibitor for GERD and acid peptic disorders.'
            )
        ]

        db.session.add_all(medicines)
        db.session.commit()

        med_map = {m.name: m for m in medicines}
        today = date.today()

        print("4. Seeding Multi-Batches with distinct Expiry Tiers (RED, YELLOW, AMBER, GREEN)...")
        batches_data = [
            # Augmentin 625mg: Demonstrates multi-batch FEFO!
            # Batch 1: Expiring in 45 days (YELLOW - Critical)
            {
                'med': med_map['Augmentin 625mg'],
                'batch_number': 'AUG-2025-Y1',
                'qty': 35,
                'init_qty': 100,
                'cost': 12.50,
                'price': 18.00,
                'mfg': today - timedelta(days=320),
                'exp': today + timedelta(days=45),  # Yellow (<4 mo)
                'loc': loc_map['MAIN-A1-S1'],
                'status': 'active',
                'notes': 'Dispense first via FEFO'
            },
            # Batch 2: Expiring in 140 days (AMBER - 4-6 mo)
            {
                'med': med_map['Augmentin 625mg'],
                'batch_number': 'AUG-2025-A2',
                'qty': 80,
                'init_qty': 100,
                'cost': 12.50,
                'price': 18.00,
                'mfg': today - timedelta(days=220),
                'exp': today + timedelta(days=140),  # Amber (4-6 mo)
                'loc': loc_map['MAIN-A1-S1'],
                'status': 'active',
                'notes': 'Second FEFO priority'
            },
            # Batch 3: Expiring in 380 days (GREEN - Healthy >6 mo)
            {
                'med': med_map['Augmentin 625mg'],
                'batch_number': 'AUG-2026-G3',
                'qty': 120,
                'init_qty': 120,
                'cost': 12.80,
                'price': 18.50,
                'mfg': today - timedelta(days=60),
                'exp': today + timedelta(days=380),  # Green (>6 mo)
                'loc': loc_map['INP-D1-S1'],
                'status': 'active',
                'notes': 'Fresh shipment intake'
            },

            # Ceftriaxone 1g IV: RED - Already Expired 22 days ago!
            {
                'med': med_map['Ceftriaxone 1g IV'],
                'batch_number': 'CEF-2024-X1',
                'qty': 28,
                'init_qty': 50,
                'cost': 14.00,
                'price': 22.00,
                'mfg': today - timedelta(days=400),
                'exp': today - timedelta(days=22),  # RED (Expired)
                'loc': loc_map['QUAR-Q1-S1'],
                'status': 'active',  # Still listed as active so system safety locks and flags it
                'notes': 'LOCKED from issuing. Immediate disposal needed.'
            },
            # Ceftriaxone Batch 2: GREEN
            {
                'med': med_map['Ceftriaxone 1g IV'],
                'batch_number': 'CEF-2026-G2',
                'qty': 45,
                'init_qty': 50,
                'cost': 14.50,
                'price': 22.50,
                'mfg': today - timedelta(days=40),
                'exp': today + timedelta(days=420),  # Green
                'loc': loc_map['COLD-C1-S2'],
                'status': 'active',
                'notes': 'Standard usable stock'
            },

            # Azithromycin 500mg: YELLOW (Expiring in 75 days)
            {
                'med': med_map['Azithromycin 500mg'],
                'batch_number': 'AZI-2025-Y1',
                'qty': 50,
                'init_qty': 80,
                'cost': 8.20,
                'price': 13.50,
                'mfg': today - timedelta(days=290),
                'exp': today + timedelta(days=75),  # Yellow (<4 mo)
                'loc': loc_map['MAIN-A1-S1'],
                'status': 'active',
                'notes': 'Critical shelf-life window'
            },

            # Lipitor 20mg: AMBER (Expiring in 165 days)
            {
                'med': med_map['Lipitor 20mg'],
                'batch_number': 'LIP-2025-A1',
                'qty': 65,
                'init_qty': 100,
                'cost': 22.00,
                'price': 34.00,
                'mfg': today - timedelta(days=200),
                'exp': today + timedelta(days=165),  # Amber (4-6 mo)
                'loc': loc_map['MAIN-B2-S1'],
                'status': 'active',
                'notes': 'High-value chronic therapy'
            },

            # Panadol Extra: RED - Expired 45 days ago!
            {
                'med': med_map['Panadol Extra 500mg'],
                'batch_number': 'PAN-2024-RED',
                'qty': 60,
                'init_qty': 200,
                'cost': 2.10,
                'price': 4.50,
                'mfg': today - timedelta(days=410),
                'exp': today - timedelta(days=45),  # RED (Expired)
                'loc': loc_map['MAIN-A1-S2'],
                'status': 'active',
                'notes': 'Identified on shelf A1-S2. Locked from issue.'
            },
            # Panadol Extra: GREEN (Healthy)
            {
                'med': med_map['Panadol Extra 500mg'],
                'batch_number': 'PAN-2026-G1',
                'qty': 250,
                'init_qty': 250,
                'cost': 2.20,
                'price': 4.50,
                'mfg': today - timedelta(days=30),
                'exp': today + timedelta(days=500),  # Green
                'loc': loc_map['MAIN-A1-S2'],
                'status': 'active',
                'notes': 'Bulk intake'
            },

            # Humulin R Insulin: Cold Storage (YELLOW - 95 days)
            {
                'med': med_map['Humulin R (100 IU/ml)'],
                'batch_number': 'INS-2025-Y1',
                'qty': 18,
                'init_qty': 30,
                'cost': 35.00,
                'price': 52.00,
                'mfg': today - timedelta(days=180),
                'exp': today + timedelta(days=95),  # Yellow
                'loc': loc_map['COLD-C1-S1'],
                'status': 'active',
                'notes': 'Strict refrigerated storage required'
            },

            # Glucophage 500mg: GREEN
            {
                'med': med_map['Glucophage 500mg'],
                'batch_number': 'GLU-2026-G1',
                'qty': 180,
                'init_qty': 200,
                'cost': 6.50,
                'price': 11.00,
                'mfg': today - timedelta(days=90),
                'exp': today + timedelta(days=460),  # Green
                'loc': loc_map['MAIN-B2-S1'],
                'status': 'active',
                'notes': 'High velocity chronic medication'
            },

            # Ventolin Inhaler: GREEN
            {
                'med': med_map['Ventolin HFA Inhaler'],
                'batch_number': 'VEN-2026-G1',
                'qty': 40,
                'init_qty': 50,
                'cost': 9.00,
                'price': 16.00,
                'mfg': today - timedelta(days=70),
                'exp': today + timedelta(days=390),  # Green
                'loc': loc_map['MAIN-A1-S1'],
                'status': 'active',
                'notes': 'Respiratory rescue'
            },

            # Brufen 400mg: SLOW-MOVING demonstration!
            # Created 85 days ago, 110 units locked, zero sales in last 80 days, nearing expiry (Amber)!
            {
                'med': med_map['Brufen 400mg'],
                'batch_number': 'BRU-2025-SLOW',
                'qty': 110,
                'init_qty': 110,
                'cost': 4.50,
                'price': 8.00,
                'mfg': today - timedelta(days=220),
                'exp': today + timedelta(days=150),  # Amber (4-6 mo)
                'loc': loc_map['MAIN-A1-S2'],
                'status': 'active',
                'notes': 'Slow-moving high quantity batch nearing expiry'
            },

            # Pantocid 40mg: Low-stock demonstration (10 units vs 30 reorder)
            {
                'med': med_map['Pantocid 40mg'],
                'batch_number': 'PAN-2026-LOW',
                'qty': 10,
                'init_qty': 50,
                'cost': 7.00,
                'price': 12.00,
                'mfg': today - timedelta(days=120),
                'exp': today + timedelta(days=320),  # Green
                'loc': loc_map['MAIN-A1-S1'],
                'status': 'active',
                'notes': 'Stock depleted to 10 units'
            }
        ]

        batch_objects = []
        for bd in batches_data:
            b = Batch(
                medicine_id=bd['med'].id,
                batch_number=bd['batch_number'],
                quantity=bd['qty'],
                initial_quantity=bd['init_qty'],
                purchase_price=bd['cost'],
                selling_price=bd['price'],
                manufacturing_date=bd['mfg'],
                expiry_date=bd['exp'],
                location_id=bd['loc'],
                status=bd['status'],
                notes=bd['notes'],
                created_at=datetime.utcnow() - timedelta(days=80)
            )
            db.session.add(b)
            batch_objects.append(b)

        db.session.commit()

        print("5. Seeding Historical Movements & Transactions...")
        # Movements for initial intake
        for b in batch_objects:
            m_recv = StockMovement(
                batch_id=b.id,
                movement_type='received',
                quantity=b.initial_quantity,
                from_location_id=None,
                to_location_id=b.location_id,
                reference_no=f"PO-2026-{b.id:04d}",
                reason="Vendor procurement & shelf intake",
                user_id=inventory_lead.id,
                timestamp=datetime.utcnow() - timedelta(days=70)
            )
            db.session.add(m_recv)

        # Some dispensed movements
        aug_batch1 = batch_objects[0]
        m_issue1 = StockMovement(
            batch_id=aug_batch1.id,
            movement_type='issued',
            quantity=65,
            from_location_id=aug_batch1.location_id,
            to_location_id=None,
            reference_no="RX-2026-90112",
            reason="Outpatient prescription dispense (FEFO)",
            user_id=pharmacist.id,
            timestamp=datetime.utcnow() - timedelta(days=15)
        )
        db.session.add(m_issue1)

        # Some rack transfer movement
        m_trans = StockMovement(
            batch_id=batch_objects[3].id,  # Ceftriaxone
            movement_type='transferred',
            quantity=28,
            from_location_id=loc_map['INP-D1-S1'],
            to_location_id=loc_map['QUAR-Q1-S1'],
            reference_no="RELOC-QUAR-01",
            reason="Moved expired batch from Inpatient cart to Quarantine Shelf Q1",
            user_id=pharmacist.id,
            timestamp=datetime.utcnow() - timedelta(days=5)
        )
        db.session.add(m_trans)

        # Past disposal record
        m_disp = StockMovement(
            batch_id=batch_objects[3].id,
            movement_type='disposed',
            quantity=10,
            from_location_id=loc_map['QUAR-Q1-S1'],
            to_location_id=None,
            reference_no="INCIN-2026-001",
            reason="Clinical waste incineration of contaminated units",
            user_id=admin.id,
            timestamp=datetime.utcnow() - timedelta(days=3)
        )
        db.session.add(m_disp)

        db.session.commit()

        print("6. Running Initial Automated Expiry & Safety Audit...")
        alerts_generated = run_daily_expiry_check(user_id=admin.id)
        print(f"Generated {alerts_generated} automated expiry alerts with exact rack coordinates.")

        print("\n=== MediChain 360 Database Initialized Successfully! ===")
        print("Demo Accounts:")
        print(" - Administrator:     admin      / admin123")
        print(" - Clinical Pharma:   pharmacist / pharma123")
        print(" - Inventory Lead:    inventory  / inv123")
        print("========================================================\n")

if __name__ == '__main__':
    seed_database()
