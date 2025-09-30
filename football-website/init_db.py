from app import db, app

with app.app_context():
    db.drop_all()    # DROP old tables just in case
    db.create_all()  # CREATE new tables with all columns
    print("Database recreated with all columns!")
