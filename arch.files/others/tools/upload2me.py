# app.py
from pathlib import Path

from flask import Flask, request, render_template_string
from werkzeug.utils import secure_filename

app = Flask(__name__)

UPLOAD_FOLDER = Path(__file__).parent / "uploads"
UPLOAD_FOLDER.mkdir(exist_ok=True)

app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50 MB total

PAGE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Multiple File Upload</title>
</head>
<body>
  <h1>Upload multiple files</h1>

  <form method="post" enctype="multipart/form-data">
    <input type="file" name="files" multiple required>
    <button type="submit">Upload</button>
  </form>

  {% if uploaded_names %}
    <h2>Uploaded files</h2>
    <ul>
      {% for name in uploaded_names %}
        <li>{{ name }}</li>
      {% endfor %}
    </ul>
  {% endif %}

  {% if error %}
    <p>{{ error }}</p>
  {% endif %}
</body>
</html>
"""


@app.route("/", methods=["GET", "POST"])
def upload_files():
    uploaded_names = []
    error = None

    if request.method == "POST":
        for file in request.files.getlist("files"):
            if file and file.filename:
                filename = secure_filename(file.filename)
                if filename:
                    file.save(UPLOAD_FOLDER / filename)
                    uploaded_names.append(filename)

        if not uploaded_names:
            error = "Please choose at least one file."

    return render_template_string(
        PAGE, uploaded_names=uploaded_names, error=error
    )


@app.errorhandler(413)
def file_too_large(_error):
    return "Upload too large. The maximum request size is 50 MB.", 413


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0")
