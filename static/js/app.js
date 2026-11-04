(function () {
    "use strict";

    const root = document.documentElement;
    let deferredInstallPrompt = null;

    window.addEventListener("beforeinstallprompt", (event) => {
        event.preventDefault();
        deferredInstallPrompt = event;
        document.querySelectorAll("[data-install-app]").forEach((button) => button.classList.add("install-ready"));
    });

    function csrfToken() {
        const cookie = document.cookie
            .split("; ")
            .find((item) => item.startsWith("csrftoken="));
        return cookie ? decodeURIComponent(cookie.split("=")[1]) : "";
    }

    function showToast(message) {
        const toast = document.getElementById("appToast");
        if (!toast) return;
        toast.textContent = message;
        toast.classList.add("show");
        window.clearTimeout(showToast.timer);
        showToast.timer = window.setTimeout(() => toast.classList.remove("show"), 2800);
    }

    // Phone and PIN fields: drop anything that is not a digit as the user types or pastes.
    function setupDigitFields() {
        document.querySelectorAll("input[data-digits]").forEach((input) => {
            input.addEventListener("input", () => {
                const limit = Number(input.dataset.digits) || undefined;
                const digits = input.value.replace(/\D/g, "").slice(0, limit);
                if (digits !== input.value) input.value = digits;
            });
        });
    }

    // Brand row scrolls sideways; keep the selected brand in view.
    function setupBrandRow() {
        const active = document.querySelector(".sk-brand-row [aria-current]");
        if (!active) return;
        const row = active.parentElement;
        row.scrollLeft = active.offsetLeft - row.offsetLeft - (row.clientWidth - active.offsetWidth) / 2;
    }

    // Product page gallery: thumbnails, arrow buttons, keyboard arrows and swipe.
    function setupGallery() {
        const gallery = document.querySelector("[data-gallery]");
        const main = gallery?.querySelector("[data-gallery-main]");
        const thumbs = gallery ? [...gallery.querySelectorAll("[data-gallery-thumb]")] : [];
        if (!main || thumbs.length < 2) return;
        const name = main.alt.split(", photo")[0];
        let current = 0;
        const show = (index) => {
            current = (index + thumbs.length) % thumbs.length;
            main.src = thumbs[current].dataset.galleryThumb;
            main.alt = `${name}, photo ${current + 1} of ${thumbs.length}`;
            thumbs.forEach((thumb, i) => {
                thumb.classList.toggle("active", i === current);
                thumb.setAttribute("aria-pressed", String(i === current));
            });
            thumbs[current].scrollIntoView({ block: "nearest", inline: "nearest" });
        };
        thumbs.forEach((thumb, i) => thumb.addEventListener("click", () => show(i)));
        gallery.querySelectorAll("[data-gallery-step]").forEach((button) => {
            button.addEventListener("click", () => show(current + Number(button.dataset.galleryStep)));
        });
        gallery.addEventListener("keydown", (event) => {
            if (event.key === "ArrowLeft") show(current - 1);
            if (event.key === "ArrowRight") show(current + 1);
        });
        let startX = null;
        main.parentElement.addEventListener("touchstart", (event) => { startX = event.touches[0].clientX; }, { passive: true });
        main.parentElement.addEventListener("touchend", (event) => {
            if (startX === null) return;
            const dx = event.changedTouches[0].clientX - startX;
            if (Math.abs(dx) > 40) show(current + (dx < 0 ? 1 : -1));
            startX = null;
        });
    }

    function setupTheme() {
        const button = document.getElementById("themeToggle");
        if (!button) return;
        const update = () => {
            const dark = root.dataset.theme === "dark";
            button.querySelector("i").className = dark
                ? "bi bi-sun-fill"
                : "bi bi-moon-stars-fill";
            button.querySelector(".theme-label").textContent = dark ? "Light" : "Dark";
            button.setAttribute(
                "aria-label",
                dark ? "Switch to light theme" : "Switch to dark theme"
            );
        };
        update();
        button.addEventListener("click", () => {
            const next = root.dataset.theme === "dark" ? "light" : "dark";
            root.dataset.theme = next;
            try {
                localStorage.setItem("swiftcart-theme", next);
            } catch (error) {
                // The theme still works when storage is unavailable.
            }
            update();
        });
    }

    function setupAlerts() {
        document.querySelectorAll(".alert").forEach((alert) => {
            window.setTimeout(() => {
                if (window.bootstrap) {
                    bootstrap.Alert.getOrCreateInstance(alert).close();
                }
            }, 4500);
        });
    }

    function setupCountdown() {
        const sale = document.querySelector(".flash-sale-section");
        if (!sale) return;
        const end = new Date(sale.dataset.saleEnd).getTime();
        const hours = document.getElementById("countHours");
        const minutes = document.getElementById("countMinutes");
        const seconds = document.getElementById("countSeconds");
        let timer;
        const tick = () => {
            let remaining = end - Date.now();
            if (!(remaining > 0)) {
                // The sale is over: remove the banner instead of showing 00:00:00.
                sale.remove();
                window.clearInterval(timer);
                return;
            }
            const hourValue = Math.floor(remaining / 3600000);
            remaining %= 3600000;
            const minuteValue = Math.floor(remaining / 60000);
            const secondValue = Math.floor((remaining % 60000) / 1000);
            hours.textContent = String(hourValue).padStart(2, "0");
            minutes.textContent = String(minuteValue).padStart(2, "0");
            seconds.textContent = String(secondValue).padStart(2, "0");
        };
        timer = window.setInterval(tick, 1000);
        tick();
    }

    function notificationElement(item) {
        const wrapper = document.createElement(item.url ? "a" : "div");
        wrapper.className = `notification-item ${item.is_read ? "" : "unread"}`;
        if (item.url) wrapper.href = item.url;
        const icon = document.createElement("i");
        icon.className = `bi ${item.icon}`;
        const content = document.createElement("div");
        const title = document.createElement("strong");
        const message = document.createElement("p");
        const time = document.createElement("small");
        title.textContent = item.title;
        message.textContent = item.message;
        time.textContent = item.created_at;
        content.append(title, message, time);
        wrapper.append(icon, content);
        return wrapper;
    }

    function setupNotifications() {
        const button = document.getElementById("notificationButton");
        const list = document.getElementById("notificationList");
        const badge = document.getElementById("notificationBadge");
        if (!button || !list || !badge) return;
        let previousCount = Number(badge.textContent || 0);

        const load = async (renderList = false) => {
            try {
                const response = await fetch("/api/notifications/", {
                    headers: { Accept: "application/json" },
                });
                if (!response.ok) return;
                const data = await response.json();
                badge.textContent = data.count;
                badge.hidden = data.count === 0;
                if (data.count > previousCount && previousCount !== 0) {
                    showToast("You have a new SwiftCart notification.");
                }
                previousCount = data.count;
                if (renderList) {
                    list.replaceChildren();
                    if (!data.items.length) {
                        const empty = document.createElement("div");
                        empty.className = "notification-empty";
                        empty.textContent = "You are all caught up.";
                        list.append(empty);
                    } else {
                        data.items.forEach((item) => list.append(notificationElement(item)));
                    }
                }
            } catch (error) {
                if (renderList) list.textContent = "Unable to load alerts.";
            }
        };

        button.addEventListener("click", () => load(true));
        document
            .getElementById("markNotificationsRead")
            ?.addEventListener("click", async () => {
                await fetch("/api/notifications/read/", {
                    method: "POST",
                    headers: { "X-CSRFToken": csrfToken() },
                });
                badge.hidden = true;
                badge.textContent = "0";
                list.querySelectorAll(".unread").forEach((item) => {
                    item.classList.remove("unread");
                });
            });
        window.setInterval(() => load(false), 15000);
    }

    // "Add to cart" buttons on cards and the product page add in the background:
    // the header count updates and a toast confirms, without leaving the page.
    function setupCartForms() {
        document.addEventListener("submit", async (event) => {
            const form = event.target.closest(".js-cart-form");
            if (!form || !window.fetch) return;
            event.preventDefault();
            const button = form.querySelector('button[type="submit"]');
            const original = button?.innerHTML;
            if (button) button.disabled = true;
            try {
                const response = await fetch(form.action, {
                    method: "POST",
                    body: new FormData(form),
                    headers: { "X-CSRFToken": csrfToken(), "X-Requested-With": "XMLHttpRequest" },
                });
                const data = await response.json();
                showToast(data.message);
                if (!data.added) return;
                document.querySelectorAll("[data-cart-count]").forEach((badge) => {
                    badge.textContent = data.count;
                    badge.hidden = data.count === 0;
                    badge.classList.remove("sk-count-pop");
                    void badge.offsetWidth; // restart the pop animation
                    badge.classList.add("sk-count-pop");
                });
                document.querySelectorAll("[data-cart-link]").forEach((link) => {
                    link.setAttribute("aria-label", `Cart, ${data.count} item${data.count === 1 ? "" : "s"}`);
                });
                if (button) {
                    button.innerHTML = '<i class="bi bi-check2"></i> Added';
                    window.setTimeout(() => { button.innerHTML = original; }, 1600);
                }
            } catch (error) {
                form.submit(); // fall back to the normal page flow
            } finally {
                if (button) button.disabled = false;
            }
        });
    }

    function setupWishlist() {
        document.addEventListener("submit", async (event) => {
            const form = event.target.closest(".js-wishlist-form");
            if (!form) return;
            event.preventDefault();
            const button = form.querySelector("button");
            button.disabled = true;
            try {
                const response = await fetch(form.action, {
                    method: "POST",
                    body: new FormData(form),
                    headers: {
                        "X-CSRFToken": csrfToken(),
                        "X-Requested-With": "XMLHttpRequest",
                    },
                });
                const data = await response.json();
                if (!response.ok) throw new Error(data.message || "Wishlist update failed.");
                document
                    .querySelectorAll(
                        `.js-wishlist-form[data-product-id="${form.dataset.productId}"]`
                    )
                    .forEach((matchingForm) => {
                        const matchingButton = matchingForm.querySelector("button");
                        const icon = matchingButton.querySelector("i");
                        matchingButton.classList.toggle("active", data.active);
                        matchingButton.setAttribute("aria-pressed", String(data.active));
                        icon.className = data.active ? "bi bi-heart-fill" : "bi bi-heart";
                        const label = matchingButton.querySelector("[data-wishlist-label]");
                        if (label) {
                            label.textContent = data.active
                                ? "Remove from wishlist"
                                : "Add to wishlist";
                        }
                        matchingButton.classList.add("wishlist-pop");
                        window.setTimeout(
                            () => matchingButton.classList.remove("wishlist-pop"),
                            450
                        );
                    });
                const badge = document.getElementById("wishlistNavBadge");
                if (badge) {
                    badge.textContent = data.count;
                    badge.hidden = data.count === 0;
                }
                // On the wishlist page an unsaved product leaves the list right away.
                const wishlistGrid = form.closest("[data-wishlist-page]");
                if (wishlistGrid && !data.active) {
                    form.closest("[data-wishlist-page] > *")?.remove();
                    const countLabel = document.querySelector("[data-wishlist-count]");
                    if (countLabel) countLabel.textContent = `${data.count} saved`;
                    const emptyTemplate = document.getElementById("wishlistEmptyTemplate");
                    if (!wishlistGrid.children.length && emptyTemplate) {
                        wishlistGrid.append(emptyTemplate.content.cloneNode(true));
                    }
                }
                showToast(data.message);
            } catch (error) {
                showToast(error.message || "Could not update wishlist.");
            } finally {
                button.disabled = false;
            }
        });
    }

    function setupChat() {
        const shell = document.querySelector(".support-chat");
        const toggle = document.getElementById("chatToggle");
        const close = document.getElementById("chatClose");
        const windowElement = document.getElementById("chatWindow");
        const messages = document.getElementById("chatMessages");
        const form = document.getElementById("chatForm");
        const input = document.getElementById("chatInput");
        if (!shell || !toggle || !windowElement || !messages || !form || !input) return;
        const endpoint = shell.dataset.chatEndpoint;
        let pollTimer = null;

        const name = shell.dataset.chatName;
        let lastMessageId;

        const welcome = () => {
            const card = document.createElement("div");
            card.className = "chat-welcome";
            const icon = document.createElement("span");
            icon.className = "chat-welcome-icon";
            icon.setAttribute("aria-hidden", "true");
            icon.innerHTML = '<i class="bi bi-emoji-smile"></i>';
            const title = document.createElement("strong");
            title.textContent = name ? `Hi ${name}! 👋` : "Hi there! 👋";
            const text = document.createElement("p");
            text.textContent =
                "Ask about orders, returns, payments or products. Our assistant answers instantly, and a real person from our team can join the chat.";
            card.append(icon, title, text);
            return card;
        };

        const render = (items) => {
            const newest = items.length ? items[items.length - 1].id : null;
            if (newest === lastMessageId) return;
            lastMessageId = newest;
            messages.replaceChildren(welcome());
            items.forEach((item) => {
                const bubble = document.createElement("div");
                bubble.className =
                    item.sender === "customer"
                        ? "user-message"
                        : item.sender === "agent"
                          ? "agent-message"
                          : "bot-message";
                const body = document.createElement("span");
                const time = document.createElement("small");
                body.textContent = item.body;
                time.textContent =
                    item.sender === "customer" ? item.created_at : `${item.sender_label} · ${item.created_at}`;
                bubble.append(body, time);
                messages.append(bubble);
            });
            messages.scrollTop = messages.scrollHeight;
        };

        const load = async () => {
            try {
                const response = await fetch(endpoint, {
                    headers: { Accept: "application/json" },
                });
                if (response.ok) render((await response.json()).messages);
            } catch (error) {
                // Poll again after a transient connection failure.
            }
        };

        const open = () => {
            windowElement.classList.add("open");
            shell.classList.add("is-open");
            toggle.setAttribute("aria-expanded", "true");
            toggle.setAttribute("aria-label", "Close support chat");
            if (!messages.childElementCount) messages.append(welcome());
            load();
            window.clearInterval(pollTimer);
            pollTimer = window.setInterval(load, 4000);
            window.setTimeout(() => input.focus(), 120);
        };
        const hide = () => {
            windowElement.classList.remove("open");
            shell.classList.remove("is-open");
            toggle.setAttribute("aria-expanded", "false");
            toggle.setAttribute("aria-label", "Open support chat");
            window.clearInterval(pollTimer);
        };
        toggle.addEventListener("click", () =>
            windowElement.classList.contains("open") ? hide() : open()
        );
        document.querySelectorAll("[data-open-chat]").forEach((button) =>
            button.addEventListener("click", open)
        );
        close.addEventListener("click", hide);

        const send = async (message) => {
            if (!message.trim()) return;
            const body = new URLSearchParams({ message: message.trim() });
            input.disabled = true;
            try {
                const response = await fetch(endpoint, {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/x-www-form-urlencoded",
                        "X-CSRFToken": csrfToken(),
                        Accept: "application/json",
                    },
                    body,
                });
                const data = await response.json();
                if (!response.ok) throw new Error(data.error || "Unable to send message.");
                render(data.messages);
                input.value = "";
            } catch (error) {
                showToast(error.message);
            } finally {
                input.disabled = false;
                input.focus();
            }
        };
        form.addEventListener("submit", (event) => {
            event.preventDefault();
            send(input.value);
        });
        document.querySelectorAll("[data-chat]").forEach((button) => {
            button.addEventListener("click", () => send(button.dataset.chat));
        });
    }

    // Staff support inbox: live thread, live conversation list and replies without a page reload.
    function setupSupportInbox() {
        const inbox = document.querySelector("[data-inbox]");
        if (!inbox) return;
        const endpoint = inbox.dataset.inbox;
        const activeId = inbox.dataset.active;
        const list = inbox.querySelector("[data-inbox-list]");
        const count = inbox.querySelector("[data-inbox-count]");
        const thread = inbox.querySelector("[data-inbox-thread]");
        const status = inbox.querySelector("[data-inbox-status]");
        const form = inbox.querySelector("[data-inbox-reply]");
        const input = form?.querySelector("textarea");
        let lastMessageId = null;

        const renderThread = (items) => {
            if (!thread) return;
            const newest = items.length ? items[items.length - 1].id : null;
            if (newest === lastMessageId) return;
            const nearBottom = thread.scrollHeight - thread.scrollTop - thread.clientHeight < 80;
            thread.replaceChildren();
            items.forEach((item) => {
                const bubble = document.createElement("div");
                bubble.className = `sk-bubble sk-bubble--${item.sender}`;
                const who = document.createElement("strong");
                const body = document.createElement("p");
                const time = document.createElement("small");
                who.textContent = item.sender_label;
                body.textContent = item.body;
                time.textContent = item.created_at;
                bubble.append(who, body, time);
                thread.append(bubble);
            });
            if (nearBottom || lastMessageId === null) thread.scrollTop = thread.scrollHeight;
            lastMessageId = newest;
        };

        const renderList = (items) => {
            if (!list) return;
            if (count) count.textContent = items.length;
            list.replaceChildren();
            items.forEach((item) => {
                const link = document.createElement("a");
                link.href = `?conversation=${item.id}`;
                link.className = `sk-convo${String(item.id) === activeId ? " active" : ""}`;
                const avatar = document.createElement("span");
                avatar.className = "sk-avatar";
                avatar.style.cssText = "width: 38px; height: 38px";
                avatar.textContent = item.name === "Guest shopper" ? "?" : item.name[0].toUpperCase();
                const text = document.createElement("span");
                text.style.minWidth = "0";
                const name = document.createElement("strong");
                const preview = document.createElement("small");
                name.textContent = item.name;
                preview.textContent = item.preview;
                text.append(name, preview);
                const dot = document.createElement("span");
                dot.className = `sk-dot${item.status === "closed" ? " closed" : item.awaiting_reply ? " waiting" : ""}`;
                dot.setAttribute(
                    "aria-label",
                    item.status === "closed" ? "Closed" : item.awaiting_reply ? "Awaiting reply" : "Open"
                );
                link.append(avatar, text, dot);
                list.append(link);
            });
            if (!items.length) {
                const empty = document.createElement("p");
                empty.className = "sk-muted";
                empty.style.padding = "8px";
                empty.textContent = "No support conversations yet.";
                list.append(empty);
            }
        };

        const load = async () => {
            try {
                const url = activeId ? `${endpoint}?conversation=${activeId}` : endpoint;
                const response = await fetch(url, { headers: { Accept: "application/json" } });
                if (!response.ok) return;
                const data = await response.json();
                renderList(data.conversations);
                if (data.active) {
                    renderThread(data.active.messages);
                    if (status) status.textContent = data.active.status === "closed" ? "Closed" : "Open";
                }
            } catch (error) {
                // Poll again after a transient connection failure.
            }
        };

        if (thread) thread.scrollTop = thread.scrollHeight;
        load();
        window.setInterval(load, 4000);

        if (!form || !input) return;
        const send = async () => {
            const message = input.value.trim();
            if (!message) return;
            const button = form.querySelector("button[type=submit]");
            input.disabled = true;
            if (button) button.disabled = true;
            try {
                const response = await fetch(form.action, {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/x-www-form-urlencoded",
                        "X-CSRFToken": csrfToken(),
                        Accept: "application/json",
                    },
                    body: new URLSearchParams({ message }),
                });
                const data = await response.json();
                if (!response.ok) throw new Error(data.error || "Unable to send reply.");
                input.value = "";
                lastMessageId = undefined;
                renderThread(data.messages);
                thread.scrollTop = thread.scrollHeight;
                load();
            } catch (error) {
                showToast(error.message);
            } finally {
                input.disabled = false;
                if (button) button.disabled = false;
                input.focus();
            }
        };
        form.addEventListener("submit", (event) => {
            event.preventDefault();
            send();
        });
        input.addEventListener("keydown", (event) => {
            if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                send();
            }
        });
    }

    // Header: compact once the page scrolls, and "/" jumps to the search box.
    function setupHeader() {
        const header = document.querySelector(".sk-header");
        if (header) {
            let compact = false;
            let ticking = false;
            const update = () => {
                ticking = false;
                // Separate on/off thresholds stop the header from flickering when its own
                // height change nudges the scroll position.
                if (!compact && window.scrollY > 80) {
                    compact = true;
                    header.classList.add("is-scrolled");
                } else if (compact && window.scrollY < 10) {
                    compact = false;
                    header.classList.remove("is-scrolled");
                }
            };
            window.addEventListener(
                "scroll",
                () => {
                    if (!ticking) {
                        ticking = true;
                        window.requestAnimationFrame(update);
                    }
                },
                { passive: true }
            );
            update();
        }

        const search = document.getElementById("siteSearch");
        if (!search) return;
        document.addEventListener("keydown", (event) => {
            if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey) return;
            const target = event.target;
            if (target.isContentEditable || target.closest?.("input, textarea, select")) return;
            event.preventDefault();
            search.focus();
            search.select();
        });
    }

    // Checkout: picking a saved address fills the delivery fields; "New address" clears them.
    function setupAddressPicker() {
        const form = document.getElementById("checkoutForm");
        const picks = form?.querySelectorAll('input[name="saved_address"]');
        if (!picks?.length) return;
        const fields = ["full_name", "phone", "address", "city", "postal_code"];
        const saveBox = form.querySelector("[data-save-address]");
        const apply = (pick) => {
            const isNew = pick.hasAttribute("data-new");
            fields.forEach((name) => {
                const input = form.elements[name];
                if (input) input.value = isNew ? "" : pick.dataset[name] || "";
            });
            if (saveBox) saveBox.hidden = !isNew;
            if (isNew) form.elements.full_name?.focus();
        };
        picks.forEach((pick) => pick.addEventListener("change", () => apply(pick)));
    }

    function setupPayment() {
        const cards = document.querySelectorAll("[data-payment-card]");
        const upiPanel = document.getElementById("upiPaymentPanel");
        const copyButton = document.getElementById("copyUpiButton");
        const upiText = document.getElementById("upiIdText");
        if (!cards.length) return;
        const update = () => {
            cards.forEach((card) => {
                const radio = card.querySelector('input[type="radio"]');
                card.classList.toggle("active", Boolean(radio?.checked));
            });
            const selected = document.querySelector(
                'input[name="payment_method"]:checked'
            );
            if (upiPanel) upiPanel.hidden = selected?.value !== "upi";
        };
        cards.forEach((card) => {
            card.addEventListener("click", () => {
                const radio = card.querySelector('input[type="radio"]');
                if (radio) radio.checked = true;
                update();
            });
        });
        copyButton?.addEventListener("click", async () => {
            try {
                await navigator.clipboard.writeText(upiText.textContent.trim());
                showToast("UPI ID copied.");
            } catch (error) {
                window.prompt("Copy this UPI ID:", upiText.textContent.trim());
            }
        });
        update();
    }

    function setupReveal() {
        const nodes = document.querySelectorAll(".reveal-on-scroll");
        if (!("IntersectionObserver" in window)) {
            nodes.forEach((node) => node.classList.add("is-visible"));
            return;
        }
        const observer = new IntersectionObserver(
            (entries) => {
                entries.forEach((entry) => {
                    if (entry.isIntersecting) {
                        entry.target.classList.add("is-visible");
                        observer.unobserve(entry.target);
                    }
                });
            },
            { threshold: 0.08 }
        );
        nodes.forEach((node, index) => {
            node.style.transitionDelay = `${Math.min(index % 4, 3) * 70}ms`;
            observer.observe(node);
        });
    }

    function setupCatalogueFilters() {
        // Keep the selected category visible when the chip row scrolls sideways.
        const chips = document.querySelector(".shop-cats");
        const activeChip = chips?.querySelector("a.active");
        if (activeChip) {
            chips.scrollLeft = activeChip.offsetLeft - (chips.clientWidth - activeChip.offsetWidth) / 2;
        }
        const toggle = document.getElementById("mobileFilterToggle");
        const panel = document.getElementById("catalogueFilterPanel");
        if (!toggle || !panel) return;
        toggle.addEventListener("click", () => {
            const open = !panel.classList.contains("is-open");
            panel.classList.toggle("is-open", open);
            toggle.setAttribute("aria-expanded", String(open));
        });
    }

    function setupPwa() {
        const installButtons = document.querySelectorAll("[data-install-app]");
        const installModalElement = document.getElementById("installHelpModal");
        const installMessage = document.getElementById("installHelpMessage");
        const installSteps = document.getElementById("installHelpSteps");
        const isInstalled = () =>
            window.matchMedia("(display-mode: standalone)").matches ||
            window.navigator.standalone === true;

        const openInstallHelp = () => {
            const isMac = /Mac/.test(navigator.platform);
            const isSafari = /Safari/.test(navigator.userAgent) && !/Chrome|CriOS/.test(navigator.userAgent);
            if (installMessage && installSteps && isMac && isSafari) {
                installMessage.textContent = "Safari can add SwiftCart directly to your Mac Dock.";
                installSteps.innerHTML = '<div><span>1</span><p>Open the <strong>File</strong> menu.</p></div><div><span>2</span><p>Select <strong>Add to Dock</strong>.</p></div><div><span>3</span><p>Confirm the SwiftCart app name.</p></div>';
            }
            if (window.bootstrap && installModalElement) {
                bootstrap.Modal.getOrCreateInstance(installModalElement).show();
            } else {
                window.alert("Open your browser menu and choose Install SwiftCart or Add to Dock.");
            }
        };

        // Install options are pointless once the app is installed, so hide them.
        const updateButton = () => {
            installButtons.forEach((button) => {
                button.hidden = isInstalled();
            });
        };

        updateButton();
        if ("serviceWorker" in navigator) {
            window.addEventListener("load", () => {
                navigator.serviceWorker
                    .register("/service-worker.js", { updateViaCache: "none" })
                    .then((registration) => registration.update())
                    .catch(() => {});
            });
            // Reload only when an updated worker replaces an older one. On a first visit the
            // page already came from the network, so reloading would just load it twice.
            const hadController = Boolean(navigator.serviceWorker.controller);
            let refreshing = false;
            navigator.serviceWorker.addEventListener("controllerchange", () => {
                if (!hadController || refreshing) return;
                refreshing = true;
                window.location.reload();
            });
        }
        const install = async () => {
            if (isInstalled()) {
                showToast("SwiftCart is already installed on this device.");
                return;
            }
            if (!deferredInstallPrompt) {
                openInstallHelp();
                return;
            }
            deferredInstallPrompt.prompt();
            const choice = await deferredInstallPrompt.userChoice;
            deferredInstallPrompt = null;
            installButtons.forEach((button) => button.classList.remove("install-ready"));
            if (choice.outcome === "accepted") {
                showToast("Installing SwiftCart...");
            } else {
                showToast("Installation was cancelled. You can try again anytime.");
                openInstallHelp();
            }
        };
        installButtons.forEach((button) => button.addEventListener("click", install));
        window.addEventListener("appinstalled", () => {
            deferredInstallPrompt = null;
            updateButton();
            showToast("SwiftCart installed successfully.");
        });
    }

    document.addEventListener("DOMContentLoaded", () => {
        setupTheme();
        setupHeader();
        setupAlerts();
        setupCountdown();
        setupNotifications();
        setupWishlist();
        setupCartForms();
        setupGallery();
        setupChat();
        setupSupportInbox();
        setupPayment();
        setupAddressPicker();
        setupDigitFields();
        setupBrandRow();
        setupReveal();
        setupCatalogueFilters();
        setupPwa();
    });

    // Hide the loader once the page is usable; images keep loading in the background.
    function hideLoader() {
        document.getElementById("pageLoader")?.classList.add("is-hidden");
    }
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", hideLoader);
    } else {
        hideLoader();
    }
})();
