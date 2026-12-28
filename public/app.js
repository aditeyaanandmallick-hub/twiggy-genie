
"use strict";

const API = "";
const $ = (id) => document.getElementById(id);

let accessToken = sessionStorage.getItem("twiggy_access_token") || "";
let authMode = "login";
let noticeTimer = null;
let cartRefreshInProgress = false;
let chatRequestInProgress = false;
let restaurantRequestInProgress = false;
let refreshPromise = null;
let checkoutInProgress = false;
let cartData = null;

class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function parseResponse(raw) {
  try {
    return raw ? JSON.parse(raw) : {};
  } catch {
    return { detail: raw };
  }
}

async function refreshAccessToken() {
  if (refreshPromise) return refreshPromise;

  refreshPromise = (async () => {
    const response = await fetch(`${API}/api/auth/refresh`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" }
    });

    const data = parseResponse(await response.text());

    if (!response.ok || !data.access_token) {
      throw new ApiError(
        data.detail || "Your session has expired.",
        response.status
      );
    }

    accessToken = data.access_token;
    sessionStorage.setItem("twiggy_access_token", accessToken);

    return accessToken;
  })();

  try {
    return await refreshPromise;
  } finally {
    refreshPromise = null;
  }
}

async function apiRequest(path, options = {}, allowRefresh = true) {
  const headers = {
    "Content-Type": "application/json",
    ...(accessToken
      ? { Authorization: `Bearer ${accessToken}` }
      : {}),
    ...(options.headers || {})
  };

  let response;

  try {
    response = await fetch(`${API}${path}`, {
      ...options,
      credentials: "include",
      headers
    });
  } catch {
    throw new Error(
      "Cannot connect to Twiggy Genie. Check that the backend server is running."
    );
  }

  const data = parseResponse(await response.text());
  const isAuthEndpoint = path.startsWith("/api/auth/");

  if (response.status === 401 && allowRefresh && !isAuthEndpoint) {
    try {
      await refreshAccessToken();
      return apiRequest(path, options, false);
    } catch {
      // Handle the original response below.
    }
  }

  if (!response.ok) {
    const detail = data.detail;
    const message = typeof detail === "string"
      ? detail
      : detail
        ? JSON.stringify(detail)
        : `Request failed (${response.status})`;

    throw new ApiError(message, response.status);
  }

  return data;
}

function showNotice(message) {
  const notice = $("notice");
  if (!notice) return;

  notice.textContent = message;
  notice.classList.remove("hidden");

  clearTimeout(noticeTimer);

  noticeTimer = setTimeout(() => {
    notice.classList.add("hidden");
  }, 4500);
}

function setAuthMode(mode) {
  authMode = mode === "signup" ? "signup" : "login";
  const signingUp = authMode === "signup";

  $("nameField").style.display = signingUp ? "block" : "none";
  $("cityField").style.display = signingUp ? "block" : "none";
  $("dietField").style.display = signingUp ? "block" : "none";

  $("displayName").required = signingUp;
  $("signupCity").required = signingUp;

  $("authEyebrow").textContent = signingUp
    ? "JOIN THE TWIGGY FAMILY"
    : "WELCOME TO TWIGGY";

  $("authTitle").innerHTML = signingUp
    ? 'Create your<br><span>food account.</span>'
    : 'Let\'s get<br><span>something tasty.</span>';

  $("authSubtitle").textContent = signingUp
    ? "A delicious experience starts with an account."
    : "Sign in and let the cravings begin.";

  $("authSubmit").innerHTML = signingUp
    ? 'Create account <span>→</span>'
    : 'Let\'s go <span>→</span>';

  $("authSwitchText").textContent = signingUp
    ? "Already have an account?"
    : "New to Twiggy Genie?";

  $("authSwitchButton").textContent = signingUp
    ? "Sign in"
    : "Create an account";

  $("password").autocomplete = signingUp
    ? "new-password"
    : "current-password";

  $("loginError").textContent = "";
}

$("authSwitchButton").addEventListener("click", () => {
  if (!$("authSubmit").disabled) {
    setAuthMode(authMode === "login" ? "signup" : "login");
  }
});

function getAuthErrorMessage(error) {
  const message = error.message || "Authentication failed.";

  if (/already registered|already exists|duplicate/i.test(message)) {
    return "An account with this email already exists. Switch to Sign in.";
  }

  if (/incorrect|invalid credentials|wrong password|unauthorized/i.test(message)) {
    return "The email or password is incorrect. Please check and try again.";
  }

  if (/email/i.test(message) && /valid/i.test(message)) {
    return "Please enter a valid email address.";
  }

  return message;
}

async function authenticate(event) {
  event.preventDefault();

  const errorBox = $("loginError");
  const button = $("authSubmit");
  const signingUp = authMode === "signup";

  errorBox.textContent = "";

  const email = $("email").value.trim().toLowerCase();
  const password = $("password").value;

  if (!email || !password) {
    errorBox.textContent = "Enter your email address and password.";
    return;
  }

  if (signingUp) {
    if (!$("displayName").value.trim() || !$("signupCity").value.trim()) {
      errorBox.textContent = "Please complete your name and city.";
      return;
    }

    if (password.length < 8) {
      errorBox.textContent = "Your password must contain at least 8 characters.";
      return;
    }
  }

  button.disabled = true;
  button.textContent = signingUp ? "Creating account..." : "Signing in...";

  try {
    let result;

    if (signingUp) {
      result = await apiRequest("/api/auth/signup", {
        method: "POST",
        body: JSON.stringify({
          email,
          password,
          display_name: $("displayName").value.trim(),
          city: $("signupCity").value.trim(),
          diet: $("signupDiet").value,
          allergens: [],
          max_budget: null
        })
      });

      if (!result.access_token) {
        result = await apiRequest("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password })
        });
      }
    } else {
      result = await apiRequest("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password })
      });
    }

    if (!result?.access_token) {
      throw new Error("The server did not return an access token.");
    }

    setAuthenticated(result.access_token);

    showNotice(
      signingUp
        ? "Your Twiggy account is ready. Welcome!"
        : "Welcome back to Twiggy Genie!"
    );

  } catch (error) {
    errorBox.textContent = getAuthErrorMessage(error);
  } finally {
    button.disabled = false;

    button.innerHTML = authMode === "signup"
      ? 'Create account <span>→</span>'
      : 'Let\'s go <span>→</span>';
  }
}

$("loginForm").addEventListener("submit", authenticate);

function setAuthenticated(token) {
  accessToken = token;
  sessionStorage.setItem("twiggy_access_token", token);

  $("loginView").classList.add("hidden");
  $("appView").classList.remove("hidden");
  $("logoutBtn").classList.remove("hidden");
  $("genieLauncher").classList.remove("hidden");

  closeGenie();
  showRestaurantView();
  loadRestaurants();

  refreshCartData().catch((error) => {
    if (!handleSessionError(error)) {
      console.error("Initial cart refresh failed:", error);
    }
  });
}

function resetChat() {
  $("chatMessages").replaceChildren();

  addChatMessage(
    "Hello! I'm Genie. Tell me what you're craving!",
    "genie"
  );
}

async function logout(message = "") {
  const token = accessToken;

  accessToken = "";
  sessionStorage.removeItem("twiggy_access_token");
  cartData = null;

  if (token) {
    try {
      await fetch(`${API}/api/auth/logout`, {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`
        }
      });
    } catch {
      // Local logout still succeeds.
    }
  }

  $("appView").classList.add("hidden");
  $("logoutBtn").classList.add("hidden");
  $("genieLauncher").classList.add("hidden");
  $("loginView").classList.remove("hidden");

  $("password").value = "";
  $("loginError").textContent = "";

  closeGenie();

  $("restaurantGrid").replaceChildren();
  $("menuList").replaceChildren();
  $("cartContent").replaceChildren();

  resetChat();
  setAuthMode("login");

  if (message) $("loginError").textContent = message;
}

$("logoutBtn").addEventListener("click", () => logout());

function handleSessionError(error) {
  if (error instanceof ApiError && error.status === 401) {
    logout("Your session expired. Please sign in again.");
    return true;
  }

  return false;
}

function normalizeList(result) {
  if (Array.isArray(result)) return result;
  if (Array.isArray(result?.restaurants)) return result.restaurants;
  if (Array.isArray(result?.items)) return result.items;
  return [];
}

function restaurantEmoji(cuisine = "") {
  const value = String(cuisine).toLowerCase();

  if (value.includes("indian")) return "🍛";
  if (value.includes("italian") || value.includes("pizza")) return "🍕";
  if (value.includes("chinese")) return "🥡";
  if (value.includes("dessert") || value.includes("sweet")) return "🍰";
  if (value.includes("fast")) return "🍔";
  if (value.includes("healthy")) return "🥗";
  if (value.includes("cafe")) return "☕";
  if (value.includes("south")) return "🥘";

  return "🍽️";
}

async function loadRestaurants() {
  if (!accessToken || restaurantRequestInProgress) return;

  restaurantRequestInProgress = true;

  const grid = $("restaurantGrid");
  grid.innerHTML =
    '<div class="empty-state">🍽️ Finding delicious places...</div>';

  const params = new URLSearchParams();
  const city = $("cityFilter").value.trim();
  const cuisine = $("cuisineFilter").value.trim();

  if (city) params.set("city", city);
  if (cuisine) params.set("cuisine", cuisine);

  params.set("open_only", "false");

  try {
    const result = await apiRequest(`/api/restaurants?${params}`);
    const restaurants = normalizeList(result);

    grid.replaceChildren();

    if (!restaurants.length) {
      grid.innerHTML =
        '<div class="empty-state">No restaurants found. Try another city or cuisine.</div>';
      return;
    }

    restaurants.forEach((restaurant, index) => {
      const card = document.createElement("article");
      card.className = "restaurant-card";
      card.style.animationDelay = `${Math.min(index * 40, 300)}ms`;

      const icon = document.createElement("div");
      icon.className = "restaurant-icon";
      icon.textContent = restaurantEmoji(restaurant.cuisine);

      const name = document.createElement("h3");
      name.textContent = restaurant.name || "Restaurant";

      const meta = document.createElement("div");
      meta.className = "restaurant-meta";
      meta.textContent = [
        restaurant.cuisine || "Multiple cuisines",
        restaurant.city || "",
        restaurant.rating ? `★ ${restaurant.rating}` : ""
      ].filter(Boolean).join(" · ");

      const description = document.createElement("p");
      description.textContent =
        restaurant.description || "Explore the menu and discover delicious dishes.";

      const bottom = document.createElement("div");
      bottom.className = "card-bottom";

      const status = document.createElement("span");
      status.className = restaurant.is_open ? "open-label" : "closed-label";
      status.textContent = restaurant.is_open ? "● Open now" : "● Currently closed";

      const button = document.createElement("button");
      button.className = "small-btn";
      button.type = "button";
      button.textContent = "Order Now →";
      button.disabled = !restaurant.id;

      button.addEventListener("click", () => loadMenu(restaurant));

      bottom.append(status, button);
      card.append(icon, name, meta, description, bottom);
      grid.append(card);
    });

  } catch (error) {
    if (handleSessionError(error)) return;

    grid.replaceChildren();

    const message = document.createElement("div");
    message.className = "empty-state";
    message.textContent = `Could not load restaurants: ${error.message}`;
    grid.append(message);

  } finally {
    restaurantRequestInProgress = false;
  }
}

function showRestaurantView() {
  $("menuView").classList.add("hidden");
  $("restaurantView").classList.remove("hidden");
}

async function loadMenu(restaurant) {
  if (!restaurant?.id) {
    showNotice("Restaurant details are unavailable.");
    return;
  }

  $("restaurantView").classList.add("hidden");
  $("menuView").classList.remove("hidden");

  $("menuTitle").textContent = `${restaurant.name || "Restaurant"} — Menu`;
  $("menuRestaurantIcon").textContent = restaurantEmoji(restaurant.cuisine);

  $("menuRestaurantMeta").textContent = [
    restaurant.cuisine || "",
    restaurant.city || "",
    restaurant.rating ? `★ ${restaurant.rating}` : "",
    restaurant.is_open ? "Open now" : "Currently closed"
  ].filter(Boolean).join(" · ");

  const menu = $("menuList");
  menu.innerHTML = '<div class="empty-state">Loading the menu...</div>';

  window.scrollTo({
    top: $("menuView").getBoundingClientRect().top + window.scrollY - 25,
    behavior: "smooth"
  });

  try {
    const result = await apiRequest(
      `/api/restaurants/${encodeURIComponent(restaurant.id)}/menu`
    );

    const dishes = Array.isArray(result)
      ? result
      : result.dishes || result.menu || [];

    menu.replaceChildren();

    if (!dishes.length) {
      menu.innerHTML =
        '<div class="empty-state">No dishes are currently listed.</div>';
      return;
    }

    dishes.forEach((dish) => {
      const card = document.createElement("article");
      card.className = "dish-card";

      const info = document.createElement("div");
      info.className = "dish-info";

      const title = document.createElement("h3");
      title.textContent = dish.name || "Dish";

      const description = document.createElement("p");

      const allergens = Array.isArray(dish.allergens)
        ? dish.allergens.join(", ")
        : typeof dish.allergens === "string"
          ? dish.allergens
          : "";

      description.textContent = [
        dish.veg_type || "",
        dish.spice_level ? `Spice: ${dish.spice_level}` : "",
        dish.jain_friendly ? "Jain friendly" : "",
        allergens ? `Allergens: ${allergens}` : ""
      ].filter(Boolean).join(" · ");

      info.append(title, description);

      const action = document.createElement("div");
      action.className = "dish-action";

      const price = document.createElement("div");
      price.className = "dish-price";
      price.textContent = `₹${dish.price ?? "—"}`;

      const add = document.createElement("button");
      add.className = "small-btn";
      add.type = "button";
      add.textContent = "Add to Cart +";

      // Add directly to the cart. Never open Genie here.
      add.addEventListener("click", async () => {
        if (!dish.id) {
          showNotice("Dish information is unavailable.");
          return;
        }

        if (!restaurant.is_open) {
          showNotice("This restaurant is currently closed.");
          return;
        }

        if (add.disabled) return;

        add.disabled = true;
        add.textContent = "Adding...";

        try {
          await apiRequest("/api/cart/items", {
            method: "POST",
            body: JSON.stringify({
              dish_id: dish.id,
              quantity: 1
            })
          });

          await refreshCartData();
          showNotice(`${dish.name || "Dish"} added to your cart.`);

        } catch (error) {
          if (!handleSessionError(error)) {
            showNotice(`Could not add item: ${error.message}`);
          }
        } finally {
          add.disabled = false;
          add.textContent = "Add to Cart +";
        }
      });

      action.append(price, add);
      card.append(info, action);
      menu.append(card);
    });

  } catch (error) {
    if (handleSessionError(error)) return;

    menu.replaceChildren();

    const message = document.createElement("div");
    message.className = "empty-state";
    message.textContent = `Could not load menu: ${error.message}`;
    menu.append(message);
  }
}

$("backToRestaurants").addEventListener("click", () => {
  showRestaurantView();

  window.scrollTo({
    top: $("restaurantView").getBoundingClientRect().top + window.scrollY - 25,
    behavior: "smooth"
  });
});

$("searchRestaurants").addEventListener("click", loadRestaurants);
$("refreshRestaurants").addEventListener("click", loadRestaurants);

$("cityFilter").addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    loadRestaurants();
  }
});

$("cuisineFilter").addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    loadRestaurants();
  }
});

document.querySelectorAll(".cuisine-tile").forEach((tile) => {
  tile.addEventListener("click", () => {
    document.querySelectorAll(".cuisine-tile").forEach((item) => {
      item.classList.remove("active");
    });

    tile.classList.add("active");
    $("cuisineFilter").value = tile.dataset.cuisine || "";

    showRestaurantView();
    loadRestaurants();

    $("restaurantView").scrollIntoView({
      behavior: "smooth",
      block: "start"
    });
  });
});

$("exploreButton").addEventListener("click", () => {
  $("exploreSection").scrollIntoView({
    behavior: "smooth",
    block: "start"
  });
});

/* Genie assistant */

function openGenie() {
  if (!accessToken) {
    showNotice("Please sign in to chat with Genie.");
    return;
  }

  $("geniePanel").classList.remove("hidden");
  $("genieLauncher").classList.add("hidden");
  $("genieLauncher").setAttribute("aria-expanded", "true");

  setTimeout(() => {
    if (!$("geniePanel").classList.contains("hidden")) {
      $("chatInput").focus();
    }
  }, 100);
}

function closeGenie() {
  $("geniePanel").classList.add("hidden");

  if (accessToken) {
    $("genieLauncher").classList.remove("hidden");
  }

  $("genieLauncher").setAttribute("aria-expanded", "false");
}

$("genieLauncher").addEventListener("click", openGenie);
$("closeGenie").addEventListener("click", closeGenie);

document.addEventListener("keydown", (event) => {
  if (
    event.key === "Escape" &&
    !$("geniePanel").classList.contains("hidden")
  ) {
    closeGenie();
  }
});

function addChatMessage(message, type) {
  const container = $("chatMessages");
  const row = document.createElement("div");

  row.className =
    `chat-message ${type === "user" ? "user-message" : "genie-message"}`;

  const avatar = document.createElement("span");
  avatar.className = "message-avatar";
  avatar.textContent = type === "user" ? "🙂" : "🧞‍♂️";

  const bubble = document.createElement("div");
  bubble.className = "message-bubble";
  bubble.textContent = String(message ?? "");

  row.append(avatar, bubble);
  container.append(row);
  container.scrollTop = container.scrollHeight;
}

async function sendChat(message) {
  const cleanMessage = String(message || "").trim();

  if (!cleanMessage || !accessToken || chatRequestInProgress) return;

  openGenie();
  chatRequestInProgress = true;

  addChatMessage(cleanMessage, "user");

  const sendButton = $("chatForm").querySelector(
    'button[type="submit"]'
  );

  if (sendButton) sendButton.disabled = true;

  try {
    const result = await apiRequest("/api/agent/chat", {
      method: "POST",
      body: JSON.stringify({
        message: cleanMessage,
        user_confirmed: false
      })
    });

    addChatMessage(result.message || "Request completed.", "genie");

    if (result.blocked) {
      showNotice("Safety protection: request blocked.");
    }

    if (
      result.action === "view_cart" ||
      result.action === "add_to_cart"
    ) {
      if (result.data?.items) {
        renderCart(result.data);
      } else {
        await refreshCartData();
      }
    } else if (cleanMessage.toLowerCase().includes("cart")) {
      await refreshCartData();
    }

  } catch (error) {
    if (!handleSessionError(error)) {
      addChatMessage(
        `I couldn't complete that request: ${error.message}`,
        "genie"
      );
    }
  } finally {
    chatRequestInProgress = false;
    if (sendButton) sendButton.disabled = false;
  }
}

/* Cart rendering and individual deletion */

function createCartButton(label, className, handler) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = className;
  button.textContent = label;
  button.addEventListener("click", handler);
  return button;
}

function renderCart(data) {
  const container = $("cartContent");

  if (!data || !Array.isArray(data.items)) {
    container.textContent = "Cart details are not available.";
    return;
  }

  cartData = data;
  container.replaceChildren();

  if (!data.items.length) {
    const empty = document.createElement("div");
    empty.className = "cart-empty-art";
    empty.textContent = "🥡";

    const message = document.createElement("p");
    message.className = "muted";
    message.textContent =
      "Your cart is currently empty. Time to find something delicious!";

    container.append(empty, message);
    return;
  }

  data.items.forEach((item) => {
    const row = document.createElement("div");
    row.className = "cart-item";

    const details = document.createElement("div");
    details.className = "cart-item-details";

    const name = document.createElement("span");
    name.textContent =
      `${item.name || item.dish || item.dish_name || "Dish"} × ${item.quantity ?? 1}`;

    const restaurant = document.createElement("small");
    restaurant.textContent = item.restaurant_name || "";

    details.append(name, restaurant);

    const amount = document.createElement("strong");

    const lineTotal = item.line_total ??
      (
        (Number(item.unit_price) || 0) *
        (Number(item.quantity) || 1)
      );

    amount.textContent = `₹${lineTotal}`;

    const remove = createCartButton(
      "Remove",
      "cart-remove-btn",
      () => removeCartItem(item.dish_id, remove)
    );

    row.append(details, amount, remove);
    container.append(row);
  });

  const totals = document.createElement("div");
  totals.className = "cart-totals";

  [
    ["Subtotal", data.subtotal],
    ["Delivery fee", data.delivery_fee],
    ["Total", data.total]
  ].forEach(([label, value]) => {
    const line = document.createElement("div");

    line.className = label === "Total" ? "cart-total" : "";
    line.textContent = `${label}: ₹${value ?? 0}`;

    totals.append(line);
  });

  container.append(totals);

  const checkout = createCartButton(
    "Place Order →",
    "primary-btn full-btn cart-checkout-btn",
    placeOrder
  );

  checkout.disabled = checkoutInProgress;

  container.append(checkout);
}

async function removeCartItem(dishId, button) {
  if (!dishId || button.disabled) return;

  button.disabled = true;
  button.textContent = "Removing...";

  try {
    await apiRequest(
      `/api/cart/items/${encodeURIComponent(dishId)}`,
      { method: "DELETE" }
    );

    await refreshCartData();
    showNotice("Item removed from your cart.");

  } catch (error) {
    if (!handleSessionError(error)) {
      showNotice(`Could not remove item: ${error.message}`);
    }

    button.disabled = false;
    button.textContent = "Remove";
  }
}

/* Direct cart refresh. This never opens Genie. */

async function refreshCartData() {
  if (!accessToken) return null;

  if (cartRefreshInProgress) return cartData;

  cartRefreshInProgress = true;

  try {
    const result = await apiRequest("/api/cart", {
      method: "GET"
    });

    renderCart(result);
    return result;

  } finally {
    cartRefreshInProgress = false;
  }
}

$("viewCartBtn").addEventListener("click", async (event) => {
  event.preventDefault();
  event.stopPropagation();

  const button = $("viewCartBtn");

  if (button.disabled || cartRefreshInProgress) return;

  button.disabled = true;
  button.textContent = "Refreshing...";

  try {
    await refreshCartData();
    showNotice("Your cart is up to date.");

  } catch (error) {
    if (!handleSessionError(error)) {
      showNotice(`Cart refresh failed: ${error.message}`);
    }
  } finally {
    button.disabled = false;
    button.textContent = "↻ Refresh cart";
  }
});

/* Checkout: preview, explicit confirmation, then place order. */

async function placeOrder() {
  if (checkoutInProgress) return;

  checkoutInProgress = true;

  try {
    const cart = await refreshCartData();

    if (!cart || !cart.items?.length) {
      showNotice("Your cart is empty.");
      return;
    }

    const restaurantIds = new Set(
      cart.items.map((item) => item.restaurant_id)
    );

    if (restaurantIds.size !== 1) {
      showNotice(
        "Please order from one restaurant at a time. Remove items from other restaurants."
      );
      return;
    }

    if (
      cart.within_budget === false
    ) {
      showNotice(
        `Your cart total exceeds your saved budget of ₹${cart.max_budget}.`
      );
      return;
    }

    const checkoutButton = $("cartContent").querySelector(
      ".cart-checkout-btn"
    );

    if (checkoutButton) {
      checkoutButton.disabled = true;
      checkoutButton.textContent = "Preparing order...";
    }

    const preview = await apiRequest("/api/orders/preview", {
      method: "POST",
      body: JSON.stringify({})
    });

    if (!preview.success || !preview.confirmation_id) {
      throw new Error(preview.message || "Could not prepare your order.");
    }

    const summary = [
      "Please review your order:",
      "",
      ...preview.items.map(
        (item) =>
          `${item.name} × ${item.quantity} — ₹${item.line_total}`
      ),
      "",
      `Subtotal: ₹${preview.subtotal}`,
      `Delivery fee: ₹${preview.delivery_fee}`,
      `Total: ₹${preview.total}`,
      "",
      "Do you want to confirm and place this order?"
    ].join("\n");

    const confirmed = window.confirm(summary);

    if (!confirmed) {
      showNotice("Checkout cancelled. Your cart is unchanged.");
      return;
    }

    const payload = {
      confirmation_id: preview.confirmation_id
    };

    let result = await apiRequest("/api/orders/place", {
      method: "POST",
      body: JSON.stringify(payload)
    });

    // Orders above ₹2,000 require a second explicit confirmation.
    if (result.requires_additional_confirmation) {
      const highValueConfirmed = window.confirm(
        `${result.reason}\n\nYour order total is ₹${preview.total}.\n\nDo you want to provide the additional confirmation?`
      );

      if (!highValueConfirmed) {
        showNotice(
          "Additional confirmation declined. No order was placed."
        );
        return;
      }

      result = await apiRequest("/api/orders/place", {
        method: "POST",
        body: JSON.stringify({
          confirmation_id: preview.confirmation_id,
          high_value_confirmation_id:
            result.high_value_confirmation_id
        })
      });
    }

    if (!result.success || !result.order_created) {
      throw new Error(
        result.reason || result.message || "The order was not created."
      );
    }

    await refreshCartData();

    showNotice(
      `Order placed successfully! Order ID: ${result.order_id}. Total: ₹${result.total}.`
    );

    // Show a clear confirmation in the cart area.
    const confirmation = document.createElement("div");
    confirmation.className = "order-success";

    const heading = document.createElement("h3");
    heading.textContent = "🎉 Order placed successfully!";

    const orderNumber = document.createElement("p");
    orderNumber.textContent = `Order ID: ${result.order_id}`;

    const orderTotal = document.createElement("p");
    orderTotal.textContent = `Total paid/recorded: ₹${result.total}`;

    const orderStatus = document.createElement("p");
    orderStatus.textContent = `Status: ${result.status}`;

    confirmation.append(
      heading,
      orderNumber,
      orderTotal,
      orderStatus
    );

    $("cartContent").append(confirmation);

  } catch (error) {
    if (!handleSessionError(error)) {
      showNotice(`Checkout failed: ${error.message}`);
    }
  } finally {
    checkoutInProgress = false;

    const checkoutButton = $("cartContent").querySelector(
      ".cart-checkout-btn"
    );

    if (checkoutButton) {
      checkoutButton.disabled = false;
      checkoutButton.textContent = "Place Order →";
    }
  }
}

/* Chat interactions */

$("chatForm").addEventListener("submit", async (event) => {
  event.preventDefault();

  const input = $("chatInput");
  const message = input.value.trim();

  if (!message || chatRequestInProgress) return;

  input.value = "";
  await sendChat(message);
});

document.querySelectorAll(".suggestion").forEach((button) => {
  button.addEventListener("click", () => {
    if (!chatRequestInProgress) {
      sendChat(button.dataset.prompt || "");
    }
  });
});

/* Restore an existing session or show the sign-in screen. */

if (accessToken) {
  setAuthenticated(accessToken);
} else {
  setAuthMode("login");
}
