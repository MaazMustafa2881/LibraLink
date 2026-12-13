from datetime import datetime, timedelta, timezone, date
from collections import Counter
from decimal import Decimal
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, current_app
from flask_login import login_required, current_user
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from extensions import db
from models import User, Book, BookCopy, Reservation, Loan, Waitlist, Notification, BookRequest, Setting
from routes.auth import admin_required
from utils.reservation import today_local, get_setting, find_available_copy

final_bp = Blueprint("final", __name__)
PKT = timezone(timedelta(hours=5))

def demo_enabled():
    return get_setting("demo_mode", 0) == 1


@final_bp.app_context_processor
def demo_context():
    return {"libralink_demo": demo_enabled()}


def local_now():
    return datetime.now(PKT)

def pickup_window(day, slot):
    first, last = slot.replace("–", "-").split("-", 1)
    def parse(value):
        for fmt in ("%I:%M %p", "%I:%M%p", "%H:%M"):
            try: return datetime.strptime(value.strip(),fmt).time()
            except ValueError: pass
        raise ValueError("Invalid pickup slot format.")
    start = datetime.combine(day, parse(first), PKT)
    end = datetime.combine(day, parse(last), PKT)
    return start, end + timedelta(minutes=get_setting("pickup_grace_minutes", 30))

def lock():
    db.session.rollback()
    db.session.execute(text("BEGIN IMMEDIATE"))

def notify(uid, title, message, kind="general"):
    db.session.add(Notification(user_id=uid, title=title, message=message, notification_type=kind))

def eligibility(uid):
    user = db.session.get(User, uid)
    if not user or not user.active or user.role != "student":
        return "Student account is inactive or invalid."
    if Loan.query.filter(Loan.user_id == uid, Loan.returned_at.is_(None), Loan.due_date < today_local()).first():
        return "Return overdue books before reserving another book."
    if Loan.query.filter(Loan.user_id == uid, Loan.fine_amount > 0, Loan.fine_paid.is_(False)).first():
        return "Clear outstanding fines before reserving."
    cutoff = today_local() - timedelta(days=7)
    missed = Reservation.query.filter(Reservation.user_id == uid, Reservation.status == "expired", Reservation.start_date >= cutoff).count()
    if missed >= get_setting("max_missed_pickups", 3):
        return "Too many missed pickups. Reservation access resumes when the seven-day window clears."
    return None

def finish_waitlist(uid, bid):
    for entry in Waitlist.query.filter(Waitlist.user_id == uid, Waitlist.book_id == bid, Waitlist.status.in_(["waiting", "notified"])).all():
        entry.status = "fulfilled"

def maintenance():
    # Request-driven, serialized maintenance. No background worker required.
    try:
        lock()
        now = local_now()
        today = now.date()
        for r in Reservation.query.filter(Reservation.status.in_(["pending", "approved"])).all():
            if pickup_window(r.start_date, r.pickup_slot)[1] < now:
                r.status = "expired"
                notify(r.user_id, "Reservation expired", f"Pickup window for {r.book_copy.book.title} has ended.", "reservation")
            elif r.status == "pending":
                reason = eligibility(r.user_id)
                if reason or not r.book_copy.book.active:
                    r.status = "rejected"
                    notify(r.user_id, "Reservation rejected", reason or "Book is inactive.", "reservation")
                else:
                    r.status = "approved"
                    notify(r.user_id, "Reservation approved", "Your QR pickup pass is ready.", "reservation")
        for entry in Waitlist.query.filter_by(status="notified").all():
            stamp = entry.notified_at
            if stamp and stamp.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc)-timedelta(hours=24):
                entry.status = "expired"
        db.session.flush()
        start = today
        if start.weekday() >= 5: start += timedelta(days=7-start.weekday())
        end = start + timedelta(days=1)
        if end.weekday() >= 5: end += timedelta(days=7-end.weekday())
        seen = set()
        for entry in Waitlist.query.filter_by(status="waiting").order_by(Waitlist.id).all():
            if entry.book_id in seen or not entry.book.active: continue
            if eligibility(entry.user_id): continue
            if Waitlist.query.filter_by(book_id=entry.book_id,status="notified").first(): continue
            if find_available_copy(entry.book_id,start,end):
                entry.status="notified"
                entry.notified_at=datetime.now(timezone.utc)
                notify(entry.user_id,"Book availability alert",f"{entry.book.title} may be available. Reserve promptly; this alert does not hold a copy.","waitlist")
                seen.add(entry.book_id)
        for loan in Loan.query.filter(Loan.returned_at.is_(None)).all():
            days = (loan.due_date-today).days
            if days <= 1:
                title = f"Loan #{loan.id}: " + ("Overdue" if days < 0 else "Return reminder")
                if not Notification.query.filter_by(user_id=loan.user_id,title=title).first():
                    notify(loan.user_id,title,f"Return {loan.book_copy.book.title} by {loan.due_date}.","loan")
        db.session.commit()
    except (SQLAlchemyError, ValueError):
        db.session.rollback()
        current_app.logger.exception("Library maintenance failed")

@final_bp.route("/library-services")
@login_required
def student_tools():
    if current_user.is_admin: abort(403)
    uid=current_user.id
    loans=Loan.query.filter_by(user_id=uid).all()
    history=Reservation.query.filter_by(user_id=uid).all()
    weights=Counter()
    used=set()
    for r in history:
        if r.status in ("approved","issued","completed"):
            b=r.book_copy.book
            used.add(b.id)
            weights[b.category_id]+=1
    popularity=Counter(r.book_copy.book_id for r in Reservation.query.filter(Reservation.status.in_(["approved","issued","completed"])).all())
    books=Book.query.filter_by(active=True).all()
    recommendations=sorted((b for b in books if b.id not in used),key=lambda b:(weights[b.category_id],popularity[b.id],b.featured),reverse=True)[:6]
    requests=BookRequest.query.filter_by(user_id=uid).order_by(BookRequest.id.desc()).all()
    return render_template("student/services.html",loans=loans,requests=requests,recommendations=recommendations,reason=eligibility(uid),today=today_local())

@final_bp.route("/loans/<int:loan_id>/extend",methods=["POST"])
@login_required
def extend(loan_id):
    if current_user.is_admin: abort(403)
    uid=current_user.id
    try:
        lock()
        loan=db.session.get(Loan,loan_id)
        if not loan: abort(404)
        if loan.user_id!=uid: abort(403)
        reason=eligibility(uid)
        if reason: raise ValueError(reason)
        if loan.returned_at or loan.due_date<today_local(): raise ValueError("Only current, non-overdue loans can be extended.")
        new=date.fromisoformat(request.form.get("due_date",""))
        if new<=loan.due_date or new.weekday()>=5: raise ValueError("Choose a later weekday.")
        if (new-loan.reservation.start_date).days>get_setting("max_borrow_days",14): raise ValueError("Extension exceeds the total borrowing limit.")
        if (new-loan.due_date).days>get_setting("max_extension_days",7): raise ValueError("Extension exceeds the allowed extension period.")
        marker=f"Loan #{loan.id}: Extended"
        if Notification.query.filter_by(user_id=uid,title=marker).first(): raise ValueError("Only one extension per loan is allowed.")
        if Reservation.query.filter(Reservation.id!=loan.reservation_id,Reservation.book_copy_id==loan.book_copy_id,Reservation.status.in_(["pending","approved","issued"]),Reservation.start_date<=new,Reservation.end_date>=loan.due_date).first(): raise ValueError("Another reservation conflicts with the extension.")
        loan.due_date=new
        loan.reservation.end_date=new
        notify(uid,marker,f"New due date: {new}.","loan")
        db.session.commit()
        flash("Loan extended successfully.","success")
    except (ValueError,SQLAlchemyError) as e:
        db.session.rollback(); flash(str(e) if isinstance(e,ValueError) else "Extension could not be saved.","warning")
    return redirect(url_for("final.student_tools"))

@final_bp.route("/book-requests/new",methods=["POST"])
@login_required
def new_request():
    if current_user.is_admin: abort(403)
    uid=current_user.id
    title=request.form.get("title","").strip(); author=request.form.get("author","").strip(); reason=request.form.get("reason","").strip()
    try:
        lock()
        if not title or len(title)>200 or len(author)>150 or len(reason)>500: raise ValueError("Enter valid book details.")
        if BookRequest.query.filter_by(user_id=uid,status="pending").count()>=3: raise ValueError("Maximum three pending book requests.")
        if BookRequest.query.filter(BookRequest.user_id==uid,BookRequest.status=="pending",db.func.lower(BookRequest.title)==title.lower()).first(): raise ValueError("Book already requested.")
        db.session.add(BookRequest(user_id=uid,title=title,author=author,reason=reason,status="pending")); db.session.commit(); flash("Book request submitted.","success")
    except (ValueError,SQLAlchemyError) as e:
        db.session.rollback(); flash(str(e) if isinstance(e,ValueError) else "Request could not be saved.","warning")
    return redirect(url_for("final.student_tools"))

DEFAULTS={"demo_mode":(0,0,1),"max_borrow_days":(14,1,60),"max_active_books":(3,1,10),"daily_late_fine":(20,0,1000),"pickup_grace_minutes":(30,0,120),"max_missed_pickups":(3,1,10),"max_extension_days":(7,1,30)}

@final_bp.route("/admin/analytics")
@admin_required
def analytics():
    loans=Loan.query.all(); reservations=Reservation.query.all()
    counts=Counter(r.status for r in reservations)
    popular=Counter(l.book_copy.book.title for l in loans)
    categories=Counter(l.book_copy.book.category.name for l in loans)
    stats={"Reservations":len(reservations),"Issued now":sum(l.returned_at is None for l in loans),"Returned":sum(l.returned_at is not None for l in loans),"Overdue":sum(l.returned_at is None and l.due_date<today_local() for l in loans),"Unpaid fines (PKR)":sum(l.fine_amount or 0 for l in loans if not l.fine_paid),"Collected fines (PKR)":sum(l.fine_amount or 0 for l in loans if l.fine_paid)}
    settings=[(k,get_setting(k,v[0]),v[1],v[2]) for k,v in DEFAULTS.items()]
    return render_template("admin/analytics.html",stats=stats,counts=counts,popular=popular.most_common(8),categories=categories.most_common(),settings=settings,copies=BookCopy.query.order_by(BookCopy.id).all(),requests=BookRequest.query.order_by(BookRequest.id.desc()).all(),queue=Waitlist.query.filter(Waitlist.status.in_(["waiting","notified"])).order_by(Waitlist.id).all())

@final_bp.route("/admin/copies/<int:copy_id>/condition",methods=["POST"])
@admin_required
def copy_condition(copy_id):
    try:
        lock()
        copy=db.session.get(BookCopy,copy_id)
        if not copy: abort(404)
        target=request.form.get("condition","")
        if target not in ("Good","Damaged","Lost"): raise ValueError("Invalid condition.")
        if Loan.query.filter(Loan.book_copy_id==copy.id,Loan.returned_at.is_(None)).first(): raise ValueError("Return or resolve the active loan before changing copy condition.")
        if Reservation.query.filter(Reservation.book_copy_id==copy.id,Reservation.status.in_(["pending","approved","issued"])).first(): raise ValueError("Cancel or complete active reservations before changing this copy.")
        copy.condition=target
        copy.status="available" if target=="Good" else target.lower()
        db.session.commit(); flash("Copy condition updated.","success")
    except (ValueError,SQLAlchemyError) as e:
        db.session.rollback(); flash(str(e) if isinstance(e,ValueError) else "Unable to update copy.","warning")
    return redirect(url_for("final.analytics")+"#copy-condition")

@final_bp.route("/admin/settings",methods=["POST"])
@admin_required
def settings():
    try:
        lock()
        for key,(default,low,high) in DEFAULTS.items():
            value=int(request.form.get(key,""))
            if not low<=value<=high: raise ValueError(f"Invalid value for {key}.")
            item=Setting.query.filter_by(key=key).first()
            if not item: item=Setting(key=key); db.session.add(item)
            item.value=str(value)
        db.session.commit(); flash("Library settings saved.","success")
    except (ValueError,SQLAlchemyError) as e:
        db.session.rollback(); flash(str(e) if isinstance(e,ValueError) else "Settings could not be saved.","warning")
    return redirect(url_for("final.analytics"))

@final_bp.route("/admin/book-requests/<int:rid>/<action>",methods=["POST"])
@admin_required
def review_request(rid,action):
    if action not in ("approved","rejected"): abort(400)
    lock(); item=db.session.get(BookRequest,rid)
    if not item: abort(404)
    if item.status=="pending":
        item.status=action; item.admin_note=request.form.get("note","").strip()[:500]
        notify(item.user_id,"Book request update",f"Your request for {item.title} was {action}. {item.admin_note}","request")
        db.session.commit(); flash("Book request updated.","success")
    return redirect(url_for("final.analytics"))
