from app.api import create_app
from app.database import Base, SessionLocal, engine
from app.services.payments import seed_orders

app = create_app()


@app.on_event("startup")
def on_startup() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        seed_orders(session)
