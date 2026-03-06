# Migraciones — Checkout Service

## Setup rápido

### 1. Instalar dependencias

```bash
pip install alembic sqlalchemy psycopg2-binary
```

### 2. Variables de entorno

Crea un archivo `.env` en la raíz (o expórtalo en tu shell).  
La URL la encuentras en tu proyecto de Supabase → **Settings → Database → Connection string → URI**:

```bash
export DATABASE_URL="postgresql://postgres:<password>@db.<project-ref>.supabase.co:5432/postgres"
```

> ⚠️ Nunca commitees `.env` ni credenciales. Ya está en `.gitignore`.

### 3. Correr la migración inicial

```bash
alembic upgrade head
```

Esto crea las 5 tablas en tu cluster de Supabase:
- `carts`
- `cart_items`
- `checkout_sessions`
- `saga_event_log`
- `orders`

### 4. Verificar

Entra al **Table Editor** de Supabase y deberías ver las 5 tablas.

---

## Flujo de trabajo para cambios futuros

```bash
# 1. Modifica app/models.py con los cambios necesarios
# 2. Genera la migración automáticamente
alembic revision --autogenerate -m "descripcion_del_cambio"
# 3. Revisa el archivo generado en migrations/versions/
# 4. Aplica
alembic upgrade head
```

## Rollback

```bash
# Revertir la última migración
alembic downgrade -1

# Revertir todo (cuidado en producción)
alembic downgrade base
```

## Estructura

```
checkoutService/
├── alembic.ini                  # Config de Alembic
├── app/
│   └── models.py                # SQLAlchemy ORM models
└── migrations/
    ├── env.py                   # Lee DATABASE_URL del entorno
    └── versions/
        └── 0001_initial_schema.py
```
