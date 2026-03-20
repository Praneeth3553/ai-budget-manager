#  AI Budget Manager

This is a full-stack budget management web app I built to help people **track their expenses, understand their spending habits, and make better financial decisions**.

The idea came from a simple problem — most budgeting apps only track expenses, but they don’t actually *help you improve*. So I tried to build something smarter using basic AI logic and analytics.



#  What this project does

#  Tracks your expenses in a smart way

* Uses a **calendar-based system**
* Lets you add daily expenses easily
* You can mark expenses as:

  * Paid
  * Not Paid
  * Not Required



#  Works based on your salary cycle

* Budget starts from your **salary credit date**
* Tracks everything until your next salary
* Carries forward remaining balance from previous month

---

### 🧠 Gives simple AI-based insights

* Predicts how much money you’ll have at the end of the month
* Warns if you might run out of money
* Suggests where you can reduce spending

Example:

> “You are spending more on food this month”
> “At this rate, you may run out of money in 5 days”

---

### 📊 Shows analytics (graphs)

* Daily spending trends
* Monthly comparison
* Category-wise breakdown (food, rent, etc.)
* Min / Max / Average spending

---

### 📊 Category insights

* Shows which category costs you the most
* Shows which one costs the least
* Gives average, min, and max spending for each

---

### 👤 Profile & settings

* You can update:

  * Salary
  * Previous balance
  * Financial details
* Simple login system included

---

## 🛠 Tech I used

* Python (Flask)
* SQLite
* HTML, CSS, JavaScript
* Chart.js for graphs
* Basic AI logic (with optional OpenAI API support)

---

## ⚙️ How to run this project

### 1. Clone the repo

```bash
git clone https://github.com/Praneeth3553/ai-budget-manager.git
cd ai-budget-manager
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. (Optional) Add API key

```bash
set OPENAI_API_KEY=your_key
```

### 4. Run the app

```bash
python app.py
```

### 5. Open in browser

```
http://127.0.0.1:5000
```

---

## 📸 Screenshots

(Add your screenshots here)

```markdown
![Dashboard](screenshots/dashboard.png)
![Calendar](screenshots/calendar.png)
![Analytics](screenshots/analytics.png)
```

---

## 🌟 What I learned

* Building a full-stack app using Flask
* Designing a real-world system (not just a demo)
* Handling user data, expenses, and logic
* Creating meaningful insights from data

---

## 🚧 Future improvements

* Add a chatbot assistant
* Improve AI predictions using ML models
* Make a mobile app version
* Deploy it online

---

## 👨‍💻 About me

I built this project to improve my skills in **full-stack development + AI-based systems** and to create something actually useful in real life.

GitHub: https://github.com/Praneeth3553

---

## ⭐ If you like it

Feel free to star the repo or suggest improvements 🙂
