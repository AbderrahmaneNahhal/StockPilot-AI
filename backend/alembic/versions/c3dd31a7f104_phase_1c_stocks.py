"""Phase 1C : registre logistique, soldes, r?servations et inventaires.

Migration additive : aucune initialisation de donn?es m?tier.
"""

from alembic import op

revision = "c3dd31a7f104"
down_revision = "b2aa0cb28c92"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "CREATE TABLE stock_locations (\n\tid UUID NOT NULL, \n\tcode VARCHAR(40) NOT NULL, \n\tname VARCHAR(150) NOT NULL, \n\ttype VARCHAR(20) NOT NULL, \n\taddress VARCHAR(500) NOT NULL, \n\tdescription VARCHAR(1000) NOT NULL, \n\tvehicle_plate VARCHAR(40) NOT NULL, \n\tresponsible_id UUID, \n\tsales_agent_id UUID, \n\tis_active BOOLEAN NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tCONSTRAINT pk_stock_locations PRIMARY KEY (id), \n\tCONSTRAINT ck_stock_locations_location_type CHECK (type IN ('WAREHOUSE','VEHICLE')), \n\tCONSTRAINT uq_stock_locations_code UNIQUE (code), \n\tCONSTRAINT fk_stock_locations_responsible_id_users FOREIGN KEY(responsible_id) REFERENCES users (id), \n\tCONSTRAINT fk_stock_locations_sales_agent_id_users FOREIGN KEY(sales_agent_id) REFERENCES users (id)\n)"
    )
    op.execute("CREATE INDEX ix_stock_locations_sales_agent_id ON stock_locations (sales_agent_id)")
    op.execute(
        "CREATE TABLE stock_operations (\n\tid UUID NOT NULL, \n\treference VARCHAR(40) NOT NULL, \n\tidempotency_key UUID NOT NULL, \n\tdigest VARCHAR(64) NOT NULL, \n\ttype VARCHAR(30) NOT NULL, \n\treason VARCHAR(1000) NOT NULL, \n\tdocument_reference VARCHAR(150) NOT NULL, \n\tsupplier_id UUID, \n\tactor_id UUID NOT NULL, \n\treversal_of UUID, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tstatus VARCHAR(20) DEFAULT 'VALIDATED' NOT NULL, \n\tCONSTRAINT pk_stock_operations PRIMARY KEY (id), \n\tCONSTRAINT ck_stock_operations_validated_operation CHECK (status = 'VALIDATED'), \n\tCONSTRAINT uq_stock_operations_reference UNIQUE (reference), \n\tCONSTRAINT uq_stock_operations_idempotency_key UNIQUE (idempotency_key), \n\tCONSTRAINT fk_stock_operations_supplier_id_suppliers FOREIGN KEY(supplier_id) REFERENCES suppliers (id), \n\tCONSTRAINT fk_stock_operations_actor_id_users FOREIGN KEY(actor_id) REFERENCES users (id), \n\tCONSTRAINT uq_stock_operations_reversal_of UNIQUE (reversal_of), \n\tCONSTRAINT fk_stock_operations_reversal_of_stock_operations FOREIGN KEY(reversal_of) REFERENCES stock_operations (id)\n)"
    )
    op.execute("CREATE INDEX ix_stock_operations_created_at ON stock_operations (created_at)")
    op.execute("CREATE INDEX ix_stock_operations_type ON stock_operations (type)")
    op.execute(
        "CREATE TABLE stock_balances (\n\tproduct_id UUID NOT NULL, \n\tlocation_id UUID NOT NULL, \n\tsaleable NUMERIC(30, 6) DEFAULT '0' NOT NULL, \n\tdamaged NUMERIC(30, 6) DEFAULT '0' NOT NULL, \n\tquarantine NUMERIC(30, 6) DEFAULT '0' NOT NULL, \n\treserved NUMERIC(30, 6) DEFAULT '0' NOT NULL, \n\tversion INTEGER DEFAULT '0' NOT NULL, \n\tinitialized BOOLEAN DEFAULT false NOT NULL, \n\tCONSTRAINT pk_stock_balances PRIMARY KEY (product_id, location_id), \n\tCONSTRAINT ck_stock_balances_stock_nonnegative CHECK (saleable >= 0 AND damaged >= 0 AND quarantine >= 0 AND reserved >= 0 AND reserved <= saleable), \n\tCONSTRAINT fk_stock_balances_product_id_products FOREIGN KEY(product_id) REFERENCES products (id), \n\tCONSTRAINT fk_stock_balances_location_id_stock_locations FOREIGN KEY(location_id) REFERENCES stock_locations (id)\n)"
    )
    op.execute(
        "CREATE TABLE stock_inventories (\n\tid UUID NOT NULL, \n\treference VARCHAR(40) NOT NULL, \n\tlocation_id UUID NOT NULL, \n\tactor_id UUID NOT NULL, \n\tstatus VARCHAR(25) NOT NULL, \n\topened_at TIMESTAMP WITH TIME ZONE, \n\tclosed_at TIMESTAMP WITH TIME ZONE, \n\toperation_id UUID, \n\treason VARCHAR(1000) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tCONSTRAINT pk_stock_inventories PRIMARY KEY (id), \n\tCONSTRAINT ck_stock_inventories_inventory_status CHECK (status IN ('DRAFT','IN_PROGRESS','PENDING_VALIDATION','VALIDATED','CANCELLED')), \n\tCONSTRAINT uq_stock_inventories_reference UNIQUE (reference), \n\tCONSTRAINT fk_stock_inventories_location_id_stock_locations FOREIGN KEY(location_id) REFERENCES stock_locations (id), \n\tCONSTRAINT fk_stock_inventories_actor_id_users FOREIGN KEY(actor_id) REFERENCES users (id), \n\tCONSTRAINT fk_stock_inventories_operation_id_stock_operations FOREIGN KEY(operation_id) REFERENCES stock_operations (id)\n)"
    )
    op.execute("CREATE INDEX ix_stock_inventories_location_id ON stock_inventories (location_id)")
    op.execute(
        "CREATE TABLE stock_thresholds (\n\tid UUID NOT NULL, \n\tproduct_id UUID NOT NULL, \n\tlocation_id UUID, \n\tminimum NUMERIC(30, 6) NOT NULL, \n\ttarget NUMERIC(30, 6), \n\tCONSTRAINT pk_stock_thresholds PRIMARY KEY (id), \n\tCONSTRAINT uq_stock_thresholds_product_id UNIQUE NULLS NOT DISTINCT (product_id, location_id), \n\tCONSTRAINT ck_stock_thresholds_threshold_valid CHECK (minimum >= 0 AND (target IS NULL OR target >= minimum)), \n\tCONSTRAINT fk_stock_thresholds_product_id_products FOREIGN KEY(product_id) REFERENCES products (id), \n\tCONSTRAINT fk_stock_thresholds_location_id_stock_locations FOREIGN KEY(location_id) REFERENCES stock_locations (id)\n)"
    )
    op.execute("CREATE INDEX ix_stock_thresholds_product_id ON stock_thresholds (product_id)")
    op.execute("CREATE INDEX ix_stock_thresholds_location_id ON stock_thresholds (location_id)")
    op.execute(
        "CREATE TABLE stock_inventory_lines (\n\tinventory_id UUID NOT NULL, \n\tproduct_id UUID NOT NULL, \n\tbalance_version INTEGER, \n\ttheoretical JSONB, \n\tcounted JSONB, \n\treason VARCHAR(1000) NOT NULL, \n\tCONSTRAINT pk_stock_inventory_lines PRIMARY KEY (inventory_id, product_id), \n\tCONSTRAINT fk_stock_inventory_lines_inventory_id_stock_inventories FOREIGN KEY(inventory_id) REFERENCES stock_inventories (id), \n\tCONSTRAINT fk_stock_inventory_lines_product_id_products FOREIGN KEY(product_id) REFERENCES products (id)\n)"
    )
    op.execute(
        "CREATE TABLE stock_movements (\n\tid UUID NOT NULL, \n\toperation_id UUID NOT NULL, \n\tproduct_id UUID NOT NULL, \n\tlocation_id UUID NOT NULL, \n\tpackaging_id UUID NOT NULL, \n\tpackaging_name VARCHAR(80) NOT NULL, \n\tpackaging_unit VARCHAR(20) NOT NULL, \n\tquantity NUMERIC(30, 6) NOT NULL, \n\tfactor NUMERIC(16, 6) NOT NULL, \n\tpackaging_version INTEGER NOT NULL, \n\tnormalized_quantity NUMERIC(30, 6) NOT NULL, \n\treason VARCHAR(1000) DEFAULT '' NOT NULL, \n\tsaleable_delta NUMERIC(30, 6) NOT NULL, \n\tdamaged_delta NUMERIC(30, 6) NOT NULL, \n\tquarantine_delta NUMERIC(30, 6) NOT NULL, \n\tCONSTRAINT pk_stock_movements PRIMARY KEY (id), \n\tCONSTRAINT ck_stock_movements_movement_quantity CHECK (factor > 0 AND quantity >= 0 AND normalized_quantity >= 0), \n\tCONSTRAINT fk_stock_movements_operation_id_stock_operations FOREIGN KEY(operation_id) REFERENCES stock_operations (id), \n\tCONSTRAINT fk_stock_movements_product_id_products FOREIGN KEY(product_id) REFERENCES products (id), \n\tCONSTRAINT fk_stock_movements_location_id_stock_locations FOREIGN KEY(location_id) REFERENCES stock_locations (id), \n\tCONSTRAINT fk_stock_movements_packaging_id_product_packagings FOREIGN KEY(packaging_id) REFERENCES product_packagings (id)\n)"
    )
    op.execute("CREATE INDEX ix_stock_movements_product_id ON stock_movements (product_id)")
    op.execute("CREATE INDEX ix_stock_movements_location_id ON stock_movements (location_id)")
    op.execute("CREATE INDEX ix_stock_movements_operation_id ON stock_movements (operation_id)")
    op.execute(
        "CREATE TABLE stock_reservations (\n\tid UUID NOT NULL, \n\tidempotency_key UUID NOT NULL, \n\tdigest VARCHAR(64) NOT NULL, \n\tproduct_id UUID NOT NULL, \n\tlocation_id UUID NOT NULL, \n\tpackaging_id UUID NOT NULL, \n\tquantity NUMERIC(30, 6) NOT NULL, \n\tfactor NUMERIC(16, 6) NOT NULL, \n\tpackaging_version INTEGER NOT NULL, \n\tremaining NUMERIC(30, 6) NOT NULL, \n\treason VARCHAR(1000) NOT NULL, \n\texternal_reference VARCHAR(150) NOT NULL, \n\tcustomer_id UUID, \n\tactor_id UUID NOT NULL, \n\texpires_at TIMESTAMP WITH TIME ZONE, \n\tstatus VARCHAR(20) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tupdated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tCONSTRAINT pk_stock_reservations PRIMARY KEY (id), \n\tCONSTRAINT ck_stock_reservations_reservation_valid CHECK (remaining >= 0 AND remaining <= quantity * factor AND status IN ('ACTIVE','RELEASED','EXPIRED')), \n\tCONSTRAINT uq_stock_reservations_idempotency_key UNIQUE (idempotency_key), \n\tCONSTRAINT fk_stock_reservations_product_id_products FOREIGN KEY(product_id) REFERENCES products (id), \n\tCONSTRAINT fk_stock_reservations_location_id_stock_locations FOREIGN KEY(location_id) REFERENCES stock_locations (id), \n\tCONSTRAINT fk_stock_reservations_packaging_id_product_packagings FOREIGN KEY(packaging_id) REFERENCES product_packagings (id), \n\tCONSTRAINT fk_stock_reservations_customer_id_customers FOREIGN KEY(customer_id) REFERENCES customers (id), \n\tCONSTRAINT fk_stock_reservations_actor_id_users FOREIGN KEY(actor_id) REFERENCES users (id)\n)"
    )
    op.execute("CREATE INDEX ix_stock_reservations_location_id ON stock_reservations (location_id)")
    op.execute("CREATE INDEX ix_stock_reservations_expires_at ON stock_reservations (expires_at)")
    op.execute("CREATE INDEX ix_stock_reservations_product_id ON stock_reservations (product_id)")
    op.execute(
        "CREATE TABLE stock_reservation_events (\n\tid UUID NOT NULL, \n\treservation_id UUID NOT NULL, \n\tidempotency_key UUID NOT NULL, \n\tquantity NUMERIC(30, 6) NOT NULL, \n\tactor_id UUID NOT NULL, \n\treason VARCHAR(1000) NOT NULL, \n\tcreated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, \n\tCONSTRAINT pk_stock_reservation_events PRIMARY KEY (id), \n\tCONSTRAINT fk_stock_reservation_events_reservation_id_stock_reservations FOREIGN KEY(reservation_id) REFERENCES stock_reservations (id), \n\tCONSTRAINT uq_stock_reservation_events_idempotency_key UNIQUE (idempotency_key), \n\tCONSTRAINT fk_stock_reservation_events_actor_id_users FOREIGN KEY(actor_id) REFERENCES users (id)\n)"
    )
    op.execute(
        "CREATE INDEX ix_stock_reservation_events_reservation_id ON stock_reservation_events (reservation_id)"
    )
    op.execute(
        "CREATE FUNCTION stock_immutable() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'Validated stock history is immutable' USING ERRCODE = '23514'; END $$"
    )
    op.execute(
        "CREATE TRIGGER stock_operations_immutable BEFORE UPDATE OR DELETE ON stock_operations FOR EACH ROW EXECUTE FUNCTION stock_immutable()"
    )
    op.execute(
        "CREATE TRIGGER stock_movements_immutable BEFORE UPDATE OR DELETE ON stock_movements FOR EACH ROW EXECUTE FUNCTION stock_immutable()"
    )
    op.execute(
        "CREATE TRIGGER stock_reservation_events_immutable BEFORE UPDATE OR DELETE ON stock_reservation_events FOR EACH ROW EXECUTE FUNCTION stock_immutable()"
    )


def downgrade():
    raise RuntimeError("Retour destructif interdit ; preparer une migration corrective explicite.")
