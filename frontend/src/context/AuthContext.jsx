/**
 * AuthContext — Supabase-only auth.
 *
 * The FastAPI backend is gone. Auth is handled entirely by Supabase Auth.
 * User profiles (role, full_name, etc.) live in the `profiles` table in Supabase.
 */

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { supabase } from "../lib/supabase";
import { setStoredToken } from "../api/client";
import { authMe, authChangePassword } from "../api/supabaseApi";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [notice, setNotice]   = useState("");
  const [user, setUser]       = useState(null);
  const [loading, setLoading] = useState(true);

  // Load profile from Supabase session on mount
  const refreshMe = useCallback(async () => {
    const { data: { session } } = await supabase.auth.getSession();
    if (!session) { setUser(null); setLoading(false); return; }
    setStoredToken("1");
    try {
      const profile = await authMe();
      setUser(profile);
    } catch {
      setUser(null);
      setStoredToken(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshMe();

    // Stay in sync with Supabase session changes (OAuth redirect, tab focus, token refresh)
    const { data: { subscription } } = supabase.auth.onAuthStateChange(async (event, session) => {
      if (event === "SIGNED_OUT" || !session) {
        setStoredToken(null);
        setUser(null);
        setLoading(false);
        return;
      }
      if (event === "SIGNED_IN" || event === "TOKEN_REFRESHED") {
        setStoredToken("1");
        try {
          const profile = await authMe();
          setUser(profile);
          setNotice("");
        } catch {
          setUser(null);
          setStoredToken(null);
        } finally {
          setLoading(false);
        }
      }
    });

    return () => subscription.unsubscribe();
  }, [refreshMe]);

  // ── Username / email + password login ─────────────────────────────────────
  const login = async (usernameOrEmail, password) => {
    // Accept either username or email — look up email from profiles if needed
    let email = usernameOrEmail;
    if (!usernameOrEmail.includes("@")) {
      const { data } = await supabase
        .from("profiles")
        .select("email")
        .eq("username", usernameOrEmail)
        .single();
      if (data?.email) email = data.email;
      else throw new Error("Invalid username or password");
    }
    const { data, error } = await supabase.auth.signInWithPassword({ email, password });
    if (error) throw new Error(error.message);
    setStoredToken("1");
    setNotice("");
    const profile = await authMe();
    setUser(profile);
    return profile;
  };

  // ── Email sign-up ─────────────────────────────────────────────────────────
  const signUpWithEmail = async (email, password, fullName) => {
    const username = email.split("@")[0].replace(/[^a-zA-Z0-9_]/g, "_");
    const { data, error } = await supabase.auth.signUp({
      email,
      password,
      options: { data: { full_name: fullName, username } },
    });
    if (error) throw new Error(error.message);
    return data;
  };

  // ── OAuth (Google, GitHub) ────────────────────────────────────────────────
  const loginWithProvider = async (provider) => {
    const { error } = await supabase.auth.signInWithOAuth({
      provider,
      options: { redirectTo: `${window.location.origin}/` },
    });
    if (error) throw new Error(error.message);
  };

  // ── Password reset ────────────────────────────────────────────────────────
  const sendPasswordReset = async (email) => {
    const { error } = await supabase.auth.resetPasswordForEmail(email, {
      redirectTo: `${window.location.origin}/reset-password`,
    });
    if (error) throw new Error(error.message);
  };

  // ── Change password (from inside the app) ────────────────────────────────
  const changePassword = async (currentPassword, newPassword) => {
    return authChangePassword(currentPassword, newPassword);
  };

  // ── Logout ────────────────────────────────────────────────────────────────
  const logout = async (message = "") => {
    setNotice(message);
    setStoredToken(null);
    setUser(null);
    await supabase.auth.signOut().catch(() => {});
  };

  const hasRole = (...roles) => Boolean(user && roles.includes(user.role));

  // Keep loginWithEmail as an alias so LoginPage works
  const loginWithEmail = login;

  return (
    <AuthContext.Provider value={{
      user, notice, loading,
      login, loginWithEmail,
      signUpWithEmail, loginWithProvider,
      sendPasswordReset, changePassword,
      logout, hasRole, refreshMe,
    }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
