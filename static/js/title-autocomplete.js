(function () {
    // the 3 boxes we talk to
    const title= document.getElementById("title");
    const author= document.getElementById("author");
    const genre= document.getElementById("genre");

    // ---------- build the dropdown box right under the title input ----------
    const wrap= document.createElement("div");
    wrap.className= "ac-wrap";
    title.parentNode.insertBefore(wrap, title);
    wrap.appendChild(title);

    const list= document.createElement("ul");
    list.className= "ac-list";
    list.id= "book-suggestions";
    list.setAttribute("role", "listbox");
    list.hidden= true;
    wrap.appendChild(list);

    const hint= document.createElement("div");
    hint.className= "form-help ac-hint";
    wrap.after(hint);

    title.setAttribute("role", "combobox");
    title.setAttribute("aria-autocomplete", "list");
    title.setAttribute("aria-controls", "book-suggestions");
    title.setAttribute("aria-expanded", "false");

    // ---------- things we need to remember ----------
    let items= [];        // the books currently shown in the dropdown
    let active= -1;       // which row is highlighted with the arrow keys (-1 = none)
    let known= {};        // lowercase title -> book, used to check if what is typed already exists
    let locked= false;    // true while author and genre are auto filled
    let timer= null;      // waits a little after typing stops
    let requestId= 0;     // so a slow old answer can't replace a newer one

    // ---------- show / hide ----------
    function openList() {
        list.hidden= false;
        title.setAttribute("aria-expanded", "true");
    }

    function closeList() {
        list.hidden= true;
        active= -1;
        title.setAttribute("aria-expanded", "false");
        title.removeAttribute("aria-activedescendant");
    }

    function setActive(i) {
        const rows= list.children;
        if (active >= 0 && rows[active]) rows[active].classList.remove("active");
        active= i;
        if (i >= 0 && rows[i]) {
            rows[i].classList.add("active");
            rows[i].scrollIntoView({ block: "nearest" });
            title.setAttribute("aria-activedescendant", rows[i].id);
        } else {
            title.removeAttribute("aria-activedescendant");
        }
    }

    // title with the typed part highlighted (text nodes only, so no HTML can sneak in)
    function highlighted(text, typed) {
        const span= document.createElement("span");
        span.className= "ac-title";
        const at= text.toLowerCase().indexOf(typed.toLowerCase());
        if (at < 0) {
            span.textContent= text;
            return span;
        }
        span.append(text.slice(0, at));
        const mark= document.createElement("mark");
        mark.textContent= text.slice(at, at + typed.length);
        span.append(mark, text.slice(at + typed.length));
        return span;
    }

    // draw one row per book
    function drawList(typed) {
        list.innerHTML= "";
        items.forEach((book, i) => {
            const li= document.createElement("li");
            li.className= "ac-item";
            li.id= "book-opt-" + i;
            li.setAttribute("role", "option");

            const text= document.createElement("div");
            text.className= "ac-text";
            const by= document.createElement("span");
            by.className= "ac-author";
            by.textContent= "by " + book.author;
            text.append(highlighted(book.title, typed), by);

            const pill= document.createElement("span");
            pill.className= "ac-genre";
            pill.textContent= book.genre;

            li.append(text, pill);
            // mousedown (not click) + preventDefault keeps the cursor inside the title box
            li.addEventListener("mousedown", e => { e.preventDefault(); chooseBook(book); });
            li.addEventListener("mousemove", () => { if (active !== i) setActive(i); });
            list.appendChild(li);
        });
    }

    // ---------- fill + lock author and genre ----------
    function lockFields(book) {
        author.value= book.author;
        genre.value= book.genre;
        author.readOnly= true;
        genre.readOnly= true;
        locked= true;
        hint.className= "form-help ac-hint found";
        // the video form puts its own wording in data-found-hint, the review form uses this default
        hint.textContent= title.dataset.foundHint || "✓ This book is already on BookBees. Author and genre are filled in, just add your rating and review.";
    }

    function unlockFields() {
        if (locked) {          // only clear what WE filled, never what the person typed
            author.value= "";
            genre.value= "";
        }
        author.readOnly= false;
        genre.readOnly= false;
        locked= false;
        hint.className= "form-help ac-hint";
        hint.textContent= title.value.trim().length >= 2 ? "New book. Please add the author and genre too." : "";
    }

    // is what is typed exactly a book we already have?
    function checkMatch() {
        const book= known[title.value.trim().toLowerCase()];
        if (book) lockFields(book);
        else if (locked || hint.textContent) unlockFields();
    }

    function chooseBook(book) {
        title.value= book.title;
        known[book.title.toLowerCase()]= book;
        closeList();
        lockFields(book);
    }

    // ---------- ask the server for suggestions ----------
    async function fetchSuggestions() {
        const typed= title.value.trim();
        const mine= ++requestId;
        if (typed.length < 2) {
            items= [];
            known= {};
            closeList();
            checkMatch();
            return;
        }
        try {
            const res= await fetch("/search_books?q=" + encodeURIComponent(typed));
            const books= await res.json();
            if (mine !== requestId) return;       // a newer keystroke already replaced this answer
            items= books;
            known= {};
            books.forEach(b => { known[b.title.toLowerCase()]= b; });
            drawList(typed);
            // no popup if nothing found, or the only result is exactly what is typed already
            const exactOnly= books.length === 1 && books[0].title.toLowerCase() === typed.toLowerCase();
            if (books.length && !exactOnly && document.activeElement === title) {
                openList();
                setActive(-1);
            } else {
                closeList();
            }
            checkMatch();
        } catch (e) {
            // server problem: the form still works like a normal form
        }
    }

    // ---------- events ----------
    title.addEventListener("input", () => {
        checkMatch();                              // instant check
        clearTimeout(timer);
        timer= setTimeout(fetchSuggestions, 200);  // then ask the server 0.2s after typing stops
    });

    title.addEventListener("keydown", e => {
        const isOpen= !list.hidden;
        if (e.key === "ArrowDown" && items.length) {
            e.preventDefault();
            if (!isOpen) openList();
            setActive(active + 1 >= items.length ? 0 : active + 1);
        } else if (e.key === "ArrowUp" && items.length) {
            e.preventDefault();
            if (!isOpen) openList();
            setActive(active - 1 < 0 ? items.length - 1 : active - 1);
        } else if (e.key === "Enter" && isOpen && active >= 0) {
            e.preventDefault();                    // pick the highlighted book, don't submit the form
            chooseBook(items[active]);
        } else if (e.key === "Escape" && isOpen) {
            e.preventDefault();
            closeList();
        }
    });

    title.addEventListener("blur", closeList);
    title.addEventListener("focus", () => {
        const exactOnly= items.length === 1 && items[0].title.toLowerCase() === title.value.trim().toLowerCase();
        if (items.length && !exactOnly && !locked) openList();
    });

    // after a validation error the page reloads with the old values, so check them again
    if (title.value.trim()) fetchSuggestions();
})();
