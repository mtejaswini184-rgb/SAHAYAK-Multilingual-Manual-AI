const API_BASE = "";

function $(id) {
    return document.getElementById(id);
}


/* =========================
   MESSAGE
========================= */

function showMessage(message, type = "error") {
    const messageBox = $("loginMessage");

    if (!messageBox) return;

    messageBox.textContent = message;
    messageBox.style.display = "block";

    messageBox.classList.remove("success", "error");

    if (type) {
        messageBox.classList.add(type);
    }
}

function clearMessage() {
    const messageBox = $("loginMessage");

    if (!messageBox) return;

    messageBox.textContent = "";
    messageBox.style.display = "none";
}


/* =========================
   LOGIN
========================= */

async function handleLogin(event) {
    event.preventDefault();

    clearMessage();

    const emailInput = $("loginEmail");
    const passwordInput = $("loginPassword");
    const submitButton = $("loginButton");

    if (!emailInput || !passwordInput) {
        console.error("Login input elements were not found.");
        showMessage("Login form configuration error.");
        return;
    }

    const email = emailInput.value.trim();
    const password = passwordInput.value;

    if (!email) {
        showMessage("Please enter your email address.");
        emailInput.focus();
        return;
    }

    if (!password) {
        showMessage("Please enter your password.");
        passwordInput.focus();
        return;
    }

    if (submitButton) {
        submitButton.disabled = true;
        submitButton.textContent = "Signing in...";
    }

    try {
        const response = await fetch(
            `${API_BASE}/api/auth/login`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    email: email,
                    password: password
                })
            }
        );

        let data;

        try {
            data = await response.json();
        } catch {
            throw new Error(
                `Server returned HTTP ${response.status}.`
            );
        }

        if (!response.ok || !data.ok) {
            throw new Error(
                data.detail ||
                data.error ||
                data.message ||
                "Invalid email or password."
            );
        }

        if (!data.token) {
            throw new Error(
                "Login succeeded but no authentication token was returned."
            );
        }

        /* Save authentication */
        localStorage.setItem(
            "sahayak_token",
            data.token
        );

        if (data.user) {
            localStorage.setItem(
                "sahayak_user",
                JSON.stringify(data.user)
            );
        }

        showMessage(
            "Login successful. Opening Sahayak...",
            "success"
        );

        /* Open main application */
        setTimeout(() => {
            window.location.href = "./index.html";
        }, 300);

    } catch (error) {

        console.error("Login error:", error);

        showMessage(
            error.message ||
            "Unable to connect to the SAHAYAK backend."
        );

        if (submitButton) {
            submitButton.disabled = false;
            submitButton.textContent = "Sign in →";
        }
    }
}


/* =========================
   SHOW / HIDE PASSWORD
========================= */

function togglePassword() {

    const passwordInput = $("loginPassword");
    const toggleButton = $("togglePassword");

    if (!passwordInput || !toggleButton) {
        return;
    }

    if (passwordInput.type === "password") {

        passwordInput.type = "text";

        toggleButton.textContent = "Hide";
        toggleButton.setAttribute(
            "aria-label",
            "Hide password"
        );

    } else {

        passwordInput.type = "password";

        toggleButton.textContent = "Show";
        toggleButton.setAttribute(
            "aria-label",
            "Show password"
        );
    }
}


/* =========================
   CREATE ACCOUNT
========================= */

async function handleRegister() {

    const registerButton = $("registerButton");

    if (!registerButton) return;

    const name = prompt("Enter your name:");

    if (name === null) return;

    const cleanName = name.trim();

    if (!cleanName) {
        showMessage("Name cannot be empty.");
        return;
    }

    const email = prompt(
        "Enter your email address:"
    );

    if (email === null) return;

    const cleanEmail = email.trim();

    if (!cleanEmail) {
        showMessage("Email cannot be empty.");
        return;
    }

    const password = prompt(
        "Create a password (minimum 6 characters):"
    );

    if (password === null) return;

    if (password.length < 6) {
        showMessage(
            "Password must contain at least 6 characters."
        );
        return;
    }

    registerButton.disabled = true;
    registerButton.textContent = "Creating account...";

    clearMessage();

    try {

        const response = await fetch(
            `${API_BASE}/api/auth/register`,
            {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    name: cleanName,
                    email: cleanEmail,
                    password: password
                })
            }
        );

        let data;

        try {
            data = await response.json();
        } catch {
            throw new Error(
                `Server returned HTTP ${response.status}.`
            );
        }

        if (!response.ok || !data.ok) {
            throw new Error(
                data.detail ||
                data.error ||
                data.message ||
                "Account creation failed."
            );
        }

        showMessage(
            "Account created successfully. You can now sign in.",
            "success"
        );

        /* Put registered email into login form */
        const emailInput = $("loginEmail");

        if (emailInput) {
            emailInput.value = cleanEmail;
        }

        const passwordInput = $("loginPassword");

        if (passwordInput) {
            passwordInput.value = "";
            passwordInput.focus();
        }

    } catch (error) {

        console.error(
            "Registration error:",
            error
        );

        showMessage(
            error.message ||
            "Unable to create the account."
        );

    } finally {

        registerButton.disabled = false;
        registerButton.textContent =
            "Create a new account";
    }
}


/* =========================
   INITIALIZE
========================= */

function initializeLoginPage() {

    const loginForm = $("loginForm");
    const toggleButton = $("togglePassword");
    const registerButton = $("registerButton");

    console.log(
        "SAHAYAK login page initialized."
    );

    if (loginForm) {
        loginForm.addEventListener(
            "submit",
            handleLogin
        );
    }

    if (toggleButton) {
        toggleButton.addEventListener(
            "click",
            togglePassword
        );
    }

    if (registerButton) {
        registerButton.addEventListener(
            "click",
            handleRegister
        );
    }
}


/* =========================
   START
========================= */

if (document.readyState === "loading") {

    document.addEventListener(
        "DOMContentLoaded",
        initializeLoginPage
    );

} else {

    initializeLoginPage();
}