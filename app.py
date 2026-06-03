from flask import Flask, render_template, request, redirect, send_file, Response, session, url_for
from datetime import datetime
import io
import json
import jaconv
import os
import shutil
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.lib.pagesizes import A4
from functools import wraps
import textwrap
# from flask_login import LoginManager, UserMixin, login_user

app = Flask(__name__)

app.secret_key = "car_app_secret"
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user" not in session:

            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper


DATA_FILE = "data.json"

# login_manager = LoginManager()
# login_manager.init_app(app)
# login_manager.login_view = "login"
# login_manager.login_message = ""

# =========================
# Flask-Login user_loader
# =========================

# class User(UserMixin):
#     def __init__(self, id):
#         self.id = id


# @login_manager.user_loader
# def load_user(user_id):

#     return User(user_id)

# ---------- データ ----------
def load_data():
    if not os.path.exists(DATA_FILE):
        return []

    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)

    except Exception as e:
        print("読込エラー:", e)
        return []


def save_data(data):
    try:
        tmp_file = DATA_FILE + ".tmp"

        with open(tmp_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()

        # backup作成
        if os.path.exists(DATA_FILE):
            shutil.copy(DATA_FILE, DATA_FILE + ".backup")

        # 安全置換
        os.replace(tmp_file, DATA_FILE)

    except Exception as e:
        print("保存エラー:", e)


def generate_case_no(data):
    today = datetime.now().strftime("%Y%m%d")

    # 今日のデータだけ
    today_list = [
        d for d in data
        if str(d.get("case_no", "")).startswith(today)
    ]

    numbers = []

    for d in today_list:
        try:
            no = str(d.get("case_no", "")).split("-")[-1]
            numbers.append(int(no))

        except Exception:
            pass

    number = max(numbers, default=0) + 1
    number = int(number)

    return f"{today}-{number:03d}"


# ---------- PDF ----------
def create_pdf(data):

    import io

    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.pdfbase.pdfmetrics import stringWidth

    buffer = io.BytesIO()

    p = canvas.Canvas(buffer, pagesize=A4)

    pdfmetrics.registerFont(UnicodeCIDFont('HeiseiKakuGo-W5'))

    width, height = A4

    margin = 50
    y = height - 80

    # =========================
    # 外枠
    # =========================
    p.rect(
        margin,
        margin,
        width - margin * 2,
        height - margin * 2
    )

    # =========================
    # タイトル
    # =========================
    p.setFont('HeiseiKakuGo-W5', 16)

    p.drawCentredString(
        width / 2,
        height - 50,
        "自動車登録申請書"
    )

    # =========================
    # 受付印
    # =========================
    stamp_w = 120
    stamp_h = 70

    stamp_x = width - margin - stamp_w
    stamp_y = height - margin - stamp_h

    p.rect(stamp_x, stamp_y, stamp_w, stamp_h)

    p.setFont('HeiseiKakuGo-W5', 7)

    case_no = str(data.get("case_no", ""))[:20]

    p.drawString(stamp_x + 5, stamp_y + 40, "受付番号")
    p.drawString(stamp_x + 5, stamp_y + 25, case_no)

    # =========================
    # 本文フォント
    # =========================
    p.setFont('HeiseiKakuGo-W5', 10)

    label_x = margin + 20
    value_x = margin + 110

    # =========================
    # 行表示関数
    # =========================
    def row(label, value):

        nonlocal y

        p.drawString(label_x, y, f"{label}：")

        p.drawString(
            value_x,
            y,
            str(value) if value else "—"
        )

        y -= 20

    # =========================
    # 複数行表示
    # =========================
    def draw_multiline(
        text,
        x,
        y,
        max_width,
        font_name,
        font_size,
        line_height=15
    ):

        p.setFont(font_name, font_size)

        lines = []

        current_line = ""

        for char in text:

            test_line = current_line + char

            if stringWidth(
                test_line,
                font_name,
                font_size
            ) <= max_width:

                current_line = test_line

            else:

                if current_line:
                    lines.append(current_line)

                current_line = char

        if current_line:
            lines.append(current_line)

        for line in lines:

            p.drawString(x, y, line)

            y -= line_height

        return y

    # =========================
    # データ表示
    # =========================
    row("氏名", data.get("name"))

    row("フリガナ", data.get("kana"))

    y = draw_multiline(
        "住所：" + str(data.get("address", "")),
        label_x,
        y,
        width - margin * 2,
        'HeiseiKakuGo-W5',
        10
    )

    y -= 10

    row("電話", data.get("phone"))

    row("メール", data.get("mail"))

    row("手続", data.get("procedure"))

    row("車種", data.get("car_type"))

    row("車台番号", data.get("vin"))

    row("ナンバー", data.get("car_no"))

    # =========================
    # PDF終了
    # =========================
    p.showPage()

    p.save()

    buffer.seek(0)

    return buffer
# ---------- 画面 ----------


@app.route("/list")
# @login_required
def list_page():
    keyword = request.args.get("q", "").strip()
    data = load_data()

    if not isinstance(data, list):
        return "データ形式が不正です", 500

    data = list(reversed(data))

    if keyword:
        data = [
            d for d in data
            if keyword in str(d.get("name", ""))
            or keyword in str(d.get("case_no", ""))
            or keyword in str(d.get("address", ""))
            or keyword in str(d.get("phone", ""))
            or keyword in str(d.get("mail", ""))
        ]

    return render_template("list.html", data=data)


@app.route("/ui")
# @login_required
def ui():
    return render_template("login.html")


# ---------- デバッグ ----------
@app.route("/debug")
def debug():
    data = load_data()
    return str(data)


@app.route("/debug_data")
def debug_data():
    data_list = load_data()
    return str(data_list)


# ---------- 登録 ----------
@app.route("/oss", methods=["GET", "POST"])
# @login_required
def oss():
    if request.method == "POST":
        data = load_data()

        if not isinstance(data, list):
            return "データ形式が不正です", 500

        # ---------- 入力取得 ----------
        name = request.form.get("name", "").strip()
        kana = request.form.get("kana", "").strip()
        kana = jaconv.hira2kata(kana)
        zip_code = request.form.get("zip", "").strip()
        address = request.form.get("address", "").strip()
        phone = request.form.get("phone", "").strip()
        mail = request.form.get("mail", "").strip()
        procedure = request.form.get("procedure", "").strip()
        car_type = request.form.get("car_type", "").strip()
        case_no = request.form.get("case_no", "").strip()

        # ---------- 必須チェック ----------

        errors = []

        if not name:
            errors.append("氏名は必須です")

        if not zip_code:
            errors.append("郵便番号は必須です")

        if not mail:
            errors.append("メールアドレスは必須です")

        if errors:
            return render_template("form.html", errors=errors)

        if not case_no:
            case_no = generate_case_no(data)

        # ---------- 重複チェック ----------
        exists = any(
            str(d.get("case_no", "")).strip() == case_no
            for d in data
        )

        if exists:
            return "同じケース番号が既に存在します", 400

        # ---------- データ追加 ----------
        data.append({
            "case_no": case_no,
            "name": name,
            "kana": kana,
            "zip": zip_code,
            "address": address,
            "phone": phone,
            "mail": mail,
            "procedure": procedure,
            "car_type": car_type,
        })

        try:
            save_data(data)
        except Exception as e:
            return f"保存エラーが発生しました: {str(e)}", 500

        return redirect(url_for("list_page"))

# ---------- 削除 ----------


@app.route("/delete/<case_no>")
# @login_required
def delete_data(case_no):
    data = load_data()

    if not isinstance(data, list):
        return "データ形式が不正です", 500

    before_count = len(data)

    data = [
        d for d in data
        if str(d.get("case_no", "")).strip() != case_no
    ]

    if len(data) == before_count:
        return "削除対象が見つかりません", 404

    try:
        save_data(data)
    except Exception as e:
        return f"削除保存エラーが発生しました: {str(e)}", 500

    return redirect(url_for("list_page"))

# ---------- PDF ----------


@app.route("/export_pdf/<case_no>")
# @login_required
def export_pdf(case_no):
    data_list = load_data()

    if not isinstance(data_list, list):
        return "データ形式が不正です", 500

    # case_noを正規化
    case_no = str(case_no).strip()

    if not case_no:
        return "ケース番号が不正です", 400

    # 対象データを検索（削除はしない）
    target = next(
        (
            d for d in data_list
            if str(d.get("case_no", "")).strip() == case_no
        ),
        None
    )

    if not target:
        return "データが見つかりません", 404

    # ここからPDF生成処理へ続く
    pdf_file = create_pdf(target)

    return send_file(
        pdf_file,
        as_attachment=True,
        download_name=f"{case_no}.pdf",
        mimetype="application/pdf"
    )


# ---------- デバッグ ----------
@app.route("/debug_json")
def debug_json():
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return f.read()


# ---------- CSV出力 ----------
@app.route("/export_csv")
# @login_required
def export_csv():
    import io
    import csv
    from flask import Response

    output = io.StringIO()
    output.write('\ufeff')

    writer = csv.writer(output)

    # データ読み込み
    data = load_data()

    if not isinstance(data, list):
        return "データ形式が不正です", 500

    if not data:
        return "出力データがありません", 404

    # データ書き込み
    for item in data:
        if not isinstance(item, dict):
            continue

        writer.writerow([
            item.get("case_no", ""),
            item.get("name", ""),
            "'" + str(item.get("zip", "")),
            item.get("address", ""),
            '="' + str(item.get("phone", "")) + '"',
            item.get("mail", ""),
            item.get("procedure", "")
        ])

    csv_data = output.getvalue()

    return Response(
        csv_data,
        mimetype="text/csv; charset=utf-8-sig",
        headers={
            "Content-Disposition": "attachment; filename=register.csv",
            "Cache-Control": "no-store"
        }
    )
    output.write('\ufeff')
    writer = csv.writer(output)

    # ヘッダー
    writer.writerow(["受付番号", "氏名", "郵便番号", "住所", "電話", "メール", "手続"])

    # データ読み込み
    data = load_data()

    if not isinstance(data, list):
        return "データ形式が不正です", 500

    if not data:
        return "出力データがありません", 404

    # データ書き込み
    for item in data:

        if not isinstance(item, dict):
            continue

        writer.writerow([
            item.get("case_no", ""),
            item.get("name", ""),
            "'" + str(item.get("zip", "")),
            item.get("address", ""),
            '="' + str(item.get("phone", "")) + '"',
            item.get("mail", ""),
            item.get("procedure", "")
        ])

    csv_data = output.getvalue()

    return Response(
        csv_data,
        mimetype="text/csv; charset=utf-8-sig",
        headers={
            "Content-Disposition": "attachment; filename=register.csv",
            "Cache-Control": "no-store"
        }
    )


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        print("\n===== LOGIN DEBUG START =====")

        # 生データ確認
        print("RAW DATA:", request.get_data())
        print("FORM DATA:", request.form)
        print("FORM KEYS:", list(request.form.keys()))

        # 取得
        userid = request.form.get("username")
        password = request.form.get("password")

        print("userid raw:", repr(userid))
        print("password raw:", repr(password))

        print("===== LOGIN DEBUG END =====\n")

        # 安全処理
        userid = (userid or "").strip()
        password = (password or "").strip()

        print("COMPARE:", userid == "admin", password == "1234")

        # 判定
        if userid == "admin" and password == "1234":

            print("LOGIN SUCCESS")

            session["user"] = userid

        return redirect("/list")

    print("LOGIN FAILED")

    return render_template(
        "login.html",
        error="ログイン失敗"
    )


@app.route("/edit/<case_no>", methods=["GET", "POST"])
# @login_required
def edit(case_no):

    data_list = load_data()

    target = None
    for d in data_list:
        if str(d.get("case_no")) == str(case_no):
            target = d
            break

    if not target:
        return "データが見つかりません"

    if request.method == "POST":

        target["name"] = request.form.get("name")
        target["zip"] = request.form.get("zip")
        target["address"] = request.form.get("address")
        target["phone"] = request.form.get("phone")
        target["mail"] = request.form.get("mail")
        target["procedure"] = request.form.get("procedure")
        target["car_type"] = request.form.get("car_type")

        save_data(data_list)

        return redirect("/list")

    return render_template("edit.html", data=target)


@app.route("/delete/<case_no>")
# @login_required
def delete(case_no):

    data_list = load_data()

    new_list = []

    for d in data_list:
        if str(d.get("case_no")) != str(case_no):
            new_list.append(d)

    save_data(new_list)

    return redirect("/list")


@app.route("/logout")
# @login_required
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
# @login_required
def dashboard():

    data = load_data()

    if not isinstance(data, list):
        data = []

    total = len(data)

    return render_template("dashboard.html", total=total)


if __name__ == "__main__":
    import os

    port = int(os.environ.get("PORT", 5001))

    app.run(host="0.0.0.0", port=port)
