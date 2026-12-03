import { createSlice, type PayloadAction } from '@reduxjs/toolkit';
import type { UserProfile } from '@/api/auth';

interface AuthState {
  token: string | null;
  user: UserProfile | null;
  isLoggedIn: boolean;
}

function readStoredUser(): UserProfile | null {
  try {
    const raw = sessionStorage.getItem('meeting_user');
    return raw ? (JSON.parse(raw) as UserProfile) : null;
  } catch {
    return null;
  }
}

const storedToken = sessionStorage.getItem('meeting_token');

const initialState: AuthState = {
  token: storedToken,
  user: readStoredUser(),
  isLoggedIn: !!storedToken,
};

const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    setAuth(state, action: PayloadAction<{ token: string; user: UserProfile }>) {
      state.token = action.payload.token;
      state.user = action.payload.user;
      state.isLoggedIn = true;
      sessionStorage.setItem('meeting_token', action.payload.token);
      sessionStorage.setItem('meeting_user', JSON.stringify(action.payload.user));
    },
    setUser(state, action: PayloadAction<UserProfile>) {
      state.user = action.payload;
      sessionStorage.setItem('meeting_user', JSON.stringify(action.payload));
    },
    clearAuth(state) {
      state.token = null;
      state.user = null;
      state.isLoggedIn = false;
      sessionStorage.removeItem('meeting_token');
      sessionStorage.removeItem('meeting_user');
    },
  },
});

export const { setAuth, setUser, clearAuth } = authSlice.actions;
export default authSlice.reducer;
