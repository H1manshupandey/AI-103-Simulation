FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 5000

ENV FLASK_ENV=production
ENV SECRET_KEY=ai103-exam-change-me-in-production

# Parse questions at startup, then launch the app
CMD python parse_questions.py && python app.py
