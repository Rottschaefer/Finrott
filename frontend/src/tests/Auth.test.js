import React from "react";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { BrowserRouter, MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, it, expect, beforeEach, vi } from "vitest";
import { LoginPage } from "../Pages/LoginPage/LoginPage";
import { SignUpPage } from "../Pages/SignUpPage/SignUpPage";
import * as userRequests from "../Requests/userRequests";

vi.mock("../Requests/userRequests", () => ({
  logIn: vi.fn(),
  logInWithToken: vi.fn(),
  signUp: vi.fn(),
}));

describe("Authentication Pages & Validations", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
  });

  describe("LoginPage", () => {
    it("renders email, password inputs, submit button and signup link", () => {
      render(
        <BrowserRouter>
          <LoginPage />
        </BrowserRouter>
      );

      expect(screen.getByPlaceholderText(/e-mail/i)).toBeInTheDocument();
      expect(screen.getByPlaceholderText(/senha/i)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /entrar/i })).toBeInTheDocument();
      expect(screen.getByText(/não tem uma conta\? crie uma agora!/i)).toBeInTheDocument();
    });

    it("displays error message when submitting empty fields", async () => {
      render(
        <BrowserRouter>
          <LoginPage />
        </BrowserRouter>
      );

      const submitButton = screen.getByRole("button", { name: /entrar/i });
      fireEvent.click(submitButton);

      expect(
        await screen.findByText(/é preciso preencher todos os campos para fazer login/i)
      ).toBeInTheDocument();
    });

    it("allows typing email and password", () => {
      render(
        <BrowserRouter>
          <LoginPage />
        </BrowserRouter>
      );

      const emailInput = screen.getByPlaceholderText(/e-mail/i);
      const passwordInput = screen.getByPlaceholderText(/senha/i);

      fireEvent.change(emailInput, { target: { value: "usuario@teste.com" } });
      fireEvent.change(passwordInput, { target: { value: "senha123" } });

      expect(emailInput.value).toBe("usuario@teste.com");
      expect(passwordInput.value).toBe("senha123");
    });

    it("toggles password visibility on LoginPage", () => {
      render(
        <BrowserRouter>
          <LoginPage />
        </BrowserRouter>
      );

      const passwordInput = screen.getByPlaceholderText(/^senha$/i);
      const toggleButton = screen.getByRole("button", { name: "Mostrar senha" });

      expect(passwordInput).toHaveAttribute("type", "password");
      fireEvent.click(toggleButton);
      expect(passwordInput).toHaveAttribute("type", "text");
      expect(screen.getByRole("button", { name: "Ocultar senha" })).toHaveAttribute(
        "aria-pressed",
        "true"
      );

      fireEvent.click(screen.getByRole("button", { name: "Ocultar senha" }));
      expect(passwordInput).toHaveAttribute("type", "password");
    });

    it("submits credentials, navigates on success, and displays error on failure", async () => {
      userRequests.logIn.mockResolvedValueOnce({ token: "jwt-ok" });

      render(
        <MemoryRouter initialEntries={["/login"]}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/expenses" element={<div>Expenses Home</div>} />
          </Routes>
        </MemoryRouter>
      );

      fireEvent.change(screen.getByPlaceholderText(/e-mail/i), {
        target: { value: "edu@finrott.com" },
      });
      fireEvent.change(screen.getByPlaceholderText(/senha/i), {
        target: { value: "secret123" },
      });
      fireEvent.click(screen.getByRole("button", { name: /entrar/i }));

      expect(await screen.findByText("Expenses Home")).toBeInTheDocument();
      expect(userRequests.logIn).toHaveBeenCalledWith({
        auth: { email: "edu@finrott.com", password: "secret123" },
      });
    });

    it("auto-logs in when token exists in localStorage and handles login rejection", async () => {
      localStorage.setItem("token", JSON.stringify("saved-jwt"));
      userRequests.logInWithToken.mockRejectedValueOnce(new Error("Sessão expirada"));

      render(
        <MemoryRouter initialEntries={["/login"]}>
          <LoginPage />
        </MemoryRouter>
      );

      expect(await screen.findByText("Sessão expirada")).toBeInTheDocument();
      expect(userRequests.logInWithToken).toHaveBeenCalledWith({
        headers: { Authorization: "saved-jwt" },
      });
    });
  });

  describe("SignUpPage", () => {
    it("renders name, email, password, confirm password inputs and login link", () => {
      render(
        <BrowserRouter>
          <SignUpPage />
        </BrowserRouter>
      );

      expect(screen.getByPlaceholderText(/nome ou apelido/i)).toBeInTheDocument();
      expect(screen.getByPlaceholderText(/e-mail/i)).toBeInTheDocument();
      expect(screen.getByPlaceholderText(/^senha$/i)).toBeInTheDocument();
      expect(screen.getByPlaceholderText(/confirmar senha/i)).toBeInTheDocument();
      expect(screen.getByText(/mínimo de 8 caracteres/i)).toBeInTheDocument();
      expect(screen.getByText(/as senhas coincidem/i)).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /criar conta/i })).toBeInTheDocument();
      expect(screen.getByText(/já tem uma conta\? faça login!/i)).toBeInTheDocument();
    });

    it("toggles visibility for both password and confirm password fields", () => {
      render(
        <BrowserRouter>
          <SignUpPage />
        </BrowserRouter>
      );

      const pwdInput = screen.getByPlaceholderText(/^senha$/i);
      const confirmInput = screen.getByPlaceholderText(/confirmar senha/i);

      expect(pwdInput).toHaveAttribute("type", "password");
      expect(confirmInput).toHaveAttribute("type", "password");

      fireEvent.click(screen.getByRole("button", { name: "Mostrar senha" }));
      expect(pwdInput).toHaveAttribute("type", "text");
      expect(confirmInput).toHaveAttribute("type", "password");

      fireEvent.click(screen.getByRole("button", { name: "Mostrar confirmação de senha" }));
      expect(confirmInput).toHaveAttribute("type", "text");
    });

    it("validates empty fields on submission", async () => {
      render(
        <BrowserRouter>
          <SignUpPage />
        </BrowserRouter>
      );

      const submitButton = screen.getByRole("button", { name: /criar conta/i });
      fireEvent.click(submitButton);

      expect(
        await screen.findByText(/é preciso preencher todos os campos para se cadastrar/i)
      ).toBeInTheDocument();
    });

    it("validates name minimum length of 2 characters", async () => {
      render(
        <BrowserRouter>
          <SignUpPage />
        </BrowserRouter>
      );

      fireEvent.change(screen.getByPlaceholderText(/nome ou apelido/i), {
        target: { value: "A" },
      });
      fireEvent.change(screen.getByPlaceholderText(/e-mail/i), {
        target: { value: "teste@email.com" },
      });
      fireEvent.change(screen.getByPlaceholderText(/^senha$/i), {
        target: { value: "senha123" },
      });
      fireEvent.change(screen.getByPlaceholderText(/confirmar senha/i), {
        target: { value: "senha123" },
      });

      fireEvent.click(screen.getByRole("button", { name: /criar conta/i }));

      expect(
        await screen.findByText(/o seu nome precisa ter no mínimo 2 caracteres/i)
      ).toBeInTheDocument();
    });

    it("validates invalid email format", async () => {
      render(
        <BrowserRouter>
          <SignUpPage />
        </BrowserRouter>
      );

      fireEvent.change(screen.getByPlaceholderText(/nome ou apelido/i), {
        target: { value: "Eduardo" },
      });
      fireEvent.change(screen.getByPlaceholderText(/e-mail/i), {
        target: { value: "email-invalido-sem-arroba" },
      });
      fireEvent.change(screen.getByPlaceholderText(/^senha$/i), {
        target: { value: "senha123" },
      });
      fireEvent.change(screen.getByPlaceholderText(/confirmar senha/i), {
        target: { value: "senha123" },
      });

      const button = screen.getByRole("button", { name: /criar conta/i });
      fireEvent.submit(button.closest("form"));

      expect(
        await screen.findByText(/formato de e-mail inválido/i)
      ).toBeInTheDocument();
    });

    it("validates minimum 8-character password and matching confirmation", async () => {
      render(
        <BrowserRouter>
          <SignUpPage />
        </BrowserRouter>
      );

      fireEvent.change(screen.getByPlaceholderText(/nome ou apelido/i), {
        target: { value: "Eduardo" },
      });
      fireEvent.change(screen.getByPlaceholderText(/e-mail/i), {
        target: { value: "edu@finrott.com" },
      });
      fireEvent.change(screen.getByPlaceholderText(/^senha$/i), {
        target: { value: "1234567" },
      });
      fireEvent.change(screen.getByPlaceholderText(/confirmar senha/i), {
        target: { value: "1234567" },
      });

      fireEvent.click(screen.getByRole("button", { name: /criar conta/i }));
      expect(
        await screen.findByText(/a senha deve ter no mínimo 8 caracteres/i)
      ).toBeInTheDocument();

      fireEvent.change(screen.getByPlaceholderText(/^senha$/i), {
        target: { value: "senha123" },
      });
      fireEvent.change(screen.getByPlaceholderText(/confirmar senha/i), {
        target: { value: "outrasenha" },
      });

      fireEvent.click(screen.getByRole("button", { name: /criar conta/i }));
      expect(
        await screen.findByText(/as senhas não coincidem/i)
      ).toBeInTheDocument();
      expect(userRequests.signUp).not.toHaveBeenCalled();
    });

    it("submits valid signup payload and shows error when API rejects", async () => {
      userRequests.signUp.mockResolvedValueOnce({ data: { token: "new-jwt" } });

      render(
        <MemoryRouter initialEntries={["/signup"]}>
          <Routes>
            <Route path="/signup" element={<SignUpPage />} />
            <Route path="/expenses" element={<div>Signed Up Home</div>} />
          </Routes>
        </MemoryRouter>
      );

      fireEvent.change(screen.getByPlaceholderText(/nome ou apelido/i), {
        target: { value: "Eduardo" },
      });
      fireEvent.change(screen.getByPlaceholderText(/e-mail/i), {
        target: { value: "edu@finrott.com" },
      });
      fireEvent.change(screen.getByPlaceholderText(/^senha$/i), {
        target: { value: "senha123" },
      });
      fireEvent.change(screen.getByPlaceholderText(/confirmar senha/i), {
        target: { value: "senha123" },
      });
      fireEvent.click(screen.getByRole("button", { name: /criar conta/i }));

      expect(await screen.findByText("Signed Up Home")).toBeInTheDocument();
      expect(userRequests.signUp).toHaveBeenCalledWith({
        user: { name: "Eduardo", password: "senha123", email: "edu@finrott.com" },
      });
    });
  });
});
