// 全域狀態變數 (供器材清單使用)
let activeCategories = []; 
let activeStatuses = [];   
let currentActiveIds = []; 
let currentIdIndex = -1; 

document.addEventListener("DOMContentLoaded", function() {
    // 0. 安全讀取後端透過 json_script / data-* 傳遞的初始資料與系統訊息
    const equipmentDataEl = document.getElementById('equipment-data');
    if (equipmentDataEl) {
        try {
            window.rawEquipmentData = JSON.parse(equipmentDataEl.textContent || '{}');
        } catch (err) {
            window.rawEquipmentData = {};
        }
    }
    const equipmentMetaEl = document.getElementById('equipmentDataMeta');
    if (equipmentMetaEl) {
        window.defaultImgPath = equipmentMetaEl.getAttribute('data-default-img') || '';
    }

    document.querySelectorAll('#djangoMessagesData [data-django-message]').forEach(el => {
        const msg = el.getAttribute('data-django-message');
        if (msg) {
            alert(msg);
        }
    });

    // 1. 表單防呆確認
    const confirmForms = document.querySelectorAll('.needs-confirmation');
    confirmForms.forEach(form => {
        form.addEventListener('submit', function(e) {
            if (!confirm('確定要執行此操作嗎？庫存數量將被更新。')) {
                e.preventDefault(); 
            }
        });
    });

    // 2. 數量輸入框自動全選
    const numberInputs = document.querySelectorAll('input[type="number"]');
    numberInputs.forEach(input => {
        input.addEventListener('focus', function() {
            this.select();
        });
    });

    // 3. 判斷如果當前是在「器材總表」頁面，則啟動以下初始化
    if (document.getElementById('gridView')) {
        let savedView = localStorage.getItem('balance_inventory_view') || 'grid';
        toggleView(savedView);
        // 💡 確保網頁一載入，就依照下拉選單的預設值進行排序
        if(document.getElementById('sortSelect')) {
            applySort(document.getElementById('sortSelect').value);
        }
        updateActiveIdList();
    }

    const sortSelect = document.getElementById('sortSelect');
    if (sortSelect) {
        sortSelect.addEventListener('change', function() {
            applySort(this.value);
        });
    }

    document.querySelectorAll('.f-cat-toggle').forEach(button => {
        button.addEventListener('click', function() {
            toggleCategoryFilter(this.getAttribute('data-val'));
        });
    });

    document.querySelectorAll('.f-status-toggle').forEach(button => {
        button.addEventListener('click', function() {
            toggleStatusFilter(this.getAttribute('data-val'));
        });
    });

    document.querySelectorAll('.sort-th').forEach(th => {
        th.addEventListener('click', function() {
            const criteria = this.getAttribute('data-sort');
            if (criteria) {
                handleTableSort(criteria);
            }
        });
    });

    document.querySelectorAll('.js-event-sort').forEach(th => {
        th.addEventListener('click', function() {
            const sortIndex = parseInt(this.getAttribute('data-sort-index'), 10);
            if (!Number.isNaN(sortIndex)) {
                sortTable(sortIndex);
            }
        });
    });

    document.addEventListener('click', function(event) {
        const toggleViewButton = event.target.closest('[data-action="toggle-view"]');
        if (toggleViewButton) {
            toggleView(toggleViewButton.getAttribute('data-view'));
            return;
        }

        const openEquipmentButton = event.target.closest('[data-action="open-equipment"]');
        if (openEquipmentButton) {
            openDetailModal(openEquipmentButton.getAttribute('data-eq-id'));
            return;
        }

        const navEquipmentButton = event.target.closest('[data-action="nav-equipment"]');
        if (navEquipmentButton) {
            navEquipment(Number(navEquipmentButton.getAttribute('data-direction')));
        }
    });

    initMobileScrollHints();
    initPriorityNavbar();
    initAppVersionWatcher();
});

function initAppVersionWatcher() {
    const metaEl = document.getElementById('appVersionMeta');
    const bannerEl = document.getElementById('appUpdateBanner');
    const textEl = document.getElementById('appUpdateBannerText');
    const reloadBtn = document.getElementById('btnAppUpdateReload');
    const dismissBtn = document.getElementById('btnAppUpdateDismiss');
    if (!metaEl || !bannerEl) return;

    const currentVersion = (metaEl.getAttribute('data-app-version') || '').trim();
    const versionUrl = (metaEl.getAttribute('data-version-url') || '').trim();
    if (!currentVersion) return;

    const THROTTLE_MS = 12 * 60 * 60 * 1000;
    const STORAGE_KEY = 'balance_version_last_check_ts';
    let memoryLastCheckTs = Date.now();
    let dismissedVersion = '';
    let latestDetectedVersion = '';
    let isChecking = false;

    const getLastCheckTs = () => {
        try {
            const raw = window.localStorage.getItem(STORAGE_KEY);
            const parsed = raw ? parseInt(raw, 10) : NaN;
            return Number.isFinite(parsed) ? parsed : memoryLastCheckTs;
        } catch (err) {
            return memoryLastCheckTs;
        }
    };

    const setLastCheckTs = ts => {
        memoryLastCheckTs = ts;
        try {
            window.localStorage.setItem(STORAGE_KEY, String(ts));
        } catch (err) {
            // 忽略無痕模式或儲存空間限制
        }
    };

    const showUpdateBanner = rawVersion => {
        if (!rawVersion) return;
        const serverVersion = String(rawVersion).trim();
        if (serverVersion && serverVersion !== currentVersion && serverVersion !== dismissedVersion) {
            latestDetectedVersion = serverVersion;
            if (textEl) {
                textEl.textContent = `系統已推出新版本（v${serverVersion}），點擊「立即更新」即可套用最新功能與修正。`;
            }
            bannerEl.classList.remove('d-none');
        }
    };

    window.notifyServerAppVersion = showUpdateBanner;
    setLastCheckTs(Date.now());

    const checkAppVersion = (force = false) => {
        if (!versionUrl || isChecking) return;
        const now = Date.now();
        if (!force && now - getLastCheckTs() < THROTTLE_MS) return;

        isChecking = true;
        setLastCheckTs(now);

        fetch(versionUrl, {
            cache: 'no-store',
            credentials: 'same-origin'
        })
            .then(resp => (resp.ok ? resp.json() : null))
            .then(data => {
                if (data && data.version) {
                    showUpdateBanner(data.version);
                }
            })
            .catch(() => {})
            .finally(() => {
                isChecking = false;
            });
    };

    if (reloadBtn) {
        reloadBtn.addEventListener('click', () => {
            window.location.reload();
        });
    }

    if (dismissBtn) {
        dismissBtn.addEventListener('click', () => {
            dismissedVersion = latestDetectedVersion;
            bannerEl.classList.add('d-none');
        });
    }

    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'visible') {
            checkAppVersion(false);
        }
    });

    window.addEventListener('pageshow', event => {
        if (event.persisted) {
            checkAppVersion(false);
        }
    });
}

function initPriorityNavbar() {
    const barEl = document.getElementById('siteNavbarBar');
    const trackEl = document.getElementById('primaryNavTrack');
    const togglerEl = document.getElementById('navOverflowToggler');
    const drawerEl = document.getElementById('mainNavbarCollapse');
    if (!barEl || !trackEl || !togglerEl || !drawerEl) return;

    const primaryItems = Array.from(trackEl.querySelectorAll('[data-nav-item]'));
    if (primaryItems.length === 0) return;

    const overflowMap = new Map();
    drawerEl.querySelectorAll('[data-overflow-item]').forEach(el => {
        const key = el.getAttribute('data-overflow-item');
        if (key) overflowMap.set(key, el);
    });

    let lastBarWidth = -1;

    const updatePriorityNav = (force = false) => {
        const barWidth = barEl.clientWidth;
        if (barWidth <= 0) return;
        if (!force && Math.abs(barWidth - lastBarWidth) < 1) return;
        lastBarWidth = barWidth;

        primaryItems.forEach(item => item.classList.remove('d-none'));

        const trackStyle = window.getComputedStyle(trackEl);
        const trackGap = parseFloat(trackStyle.columnGap || trackStyle.gap || '8') || 8;
        const widths = primaryItems.map(item => Math.ceil(item.getBoundingClientRect().width));
        const totalAll = widths.reduce((sum, w, idx) => sum + w + (idx > 0 ? trackGap : 0), 0);

        if (totalAll <= barWidth - 2) {
            overflowMap.forEach(el => el.classList.add('d-none'));
            togglerEl.classList.add('d-none');
            togglerEl.setAttribute('aria-expanded', 'false');
            if (drawerEl.classList.contains('show') || drawerEl.classList.contains('collapsing')) {
                const collapseInst = (typeof bootstrap !== 'undefined' && bootstrap.Collapse)
                    ? bootstrap.Collapse.getInstance(drawerEl)
                    : null;
                if (collapseInst) {
                    collapseInst.hide();
                } else {
                    drawerEl.classList.remove('show');
                }
            }
            return;
        }

        togglerEl.classList.remove('d-none');
        const togglerWidth = Math.ceil(togglerEl.getBoundingClientRect().width);
        const barStyle = window.getComputedStyle(barEl);
        const barGap = parseFloat(barStyle.columnGap || barStyle.gap || '8') || 8;
        const availWidth = barWidth - togglerWidth - barGap - 2;

        let usedWidth = 0;
        let firstOverflowIdx = primaryItems.length;
        for (let i = 0; i < primaryItems.length; i++) {
            const needed = widths[i] + (i > 0 ? trackGap : 0);
            if (usedWidth + needed <= availWidth) {
                usedWidth += needed;
            } else {
                firstOverflowIdx = i;
                break;
            }
        }

        primaryItems.forEach((item, idx) => {
            const key = item.getAttribute('data-nav-item');
            const overflowEl = key ? overflowMap.get(key) : null;
            const isOverflow = idx >= firstOverflowIdx;
            item.classList.toggle('d-none', isOverflow);
            if (overflowEl) {
                overflowEl.classList.toggle('d-none', !isOverflow);
            }
        });
    };

    window.refreshPriorityNavbar = updatePriorityNav;
    updatePriorityNav(true);
    window.addEventListener('resize', () => updatePriorityNav(false));

    if (typeof ResizeObserver !== 'undefined') {
        const ro = new ResizeObserver(() => updatePriorityNav(false));
        ro.observe(barEl);
    }

    if (document.fonts && document.fonts.ready) {
        document.fonts.ready.then(() => updatePriorityNav(true));
    }
}

function initMobileScrollHints() {
    const hints = Array.from(document.querySelectorAll('.mobile-scroll-hint'));
    if (hints.length === 0) return;

    const bindings = [];

    hints.forEach(hint => {
        const targetId = hint.getAttribute('data-scroll-for');
        const scroller = targetId ? document.getElementById(targetId) : hint.nextElementSibling;
        if (!scroller) return;

        const update = () => {
            const maxScroll = scroller.scrollWidth - scroller.clientWidth;
            const hasOverflow = scroller.clientWidth > 0 && maxScroll > 2;
            hint.classList.toggle('is-overflowing', hasOverflow);
            if (!hasOverflow) {
                hint.classList.remove('is-scrolled', 'is-at-end');
                return;
            }
            const startThreshold = Math.min(64, maxScroll * 0.3);
            const endThreshold = Math.min(32, maxScroll * 0.2);
            const atStart = scroller.scrollLeft <= startThreshold;
            const atEnd = scroller.scrollLeft >= maxScroll - endThreshold;

            if (atStart) {
                hint.classList.remove('is-at-end', 'is-scrolled');
            } else if (atEnd) {
                hint.classList.add('is-at-end');
                hint.classList.remove('is-scrolled');
            } else {
                hint.classList.add('is-scrolled');
            }
        };

        scroller.addEventListener('scroll', update, { passive: true });
        bindings.push({ scroller, update });
    });

    const refreshAll = () => {
        bindings.forEach(item => item.update());
    };

    window.refreshMobileScrollHints = refreshAll;
    window.addEventListener('resize', refreshAll);

    if (typeof ResizeObserver !== 'undefined') {
        const ro = new ResizeObserver(refreshAll);
        bindings.forEach(item => ro.observe(item.scroller));
    }

    refreshAll();
}

/* =========================================
   以下為器材總表專屬的 JS 邏輯函式
========================================= */

function toggleView(viewType) {
    const gridView = document.getElementById('gridView');
    const listView = document.getElementById('listView');
    const btnGrid = document.getElementById('btnGrid');
    const btnList = document.getElementById('btnList');
    if (!gridView) return; 

    if (viewType === 'list') {
        gridView.classList.add('d-none'); listView.classList.remove('d-none');
        btnList.classList.replace('btn-outline-primary', 'btn-primary'); btnList.classList.add('active');
        btnGrid.classList.replace('btn-primary', 'btn-outline-primary'); btnGrid.classList.remove('active');
        localStorage.setItem('balance_inventory_view', 'list');
    } else {
        listView.classList.add('d-none'); gridView.classList.remove('d-none');
        btnGrid.classList.replace('btn-outline-primary', 'btn-primary'); btnGrid.classList.add('active');
        btnList.classList.replace('btn-primary', 'btn-outline-primary'); btnList.classList.remove('active');
        localStorage.setItem('balance_inventory_view', 'grid');
    }
    if (typeof window.refreshMobileScrollHints === 'function') {
        window.refreshMobileScrollHints();
    }
}

function toggleCategoryFilter(val) {
    const buttons = document.querySelectorAll('.f-cat-toggle');
    if (val === 'all') {
        activeCategories = [];
    } else {
        let idx = activeCategories.indexOf(val);
        if (idx > -1) activeCategories.splice(idx, 1);
        else activeCategories.push(val);
        
        if (activeCategories.length === 4) activeCategories = [];
    }
    
    if (activeCategories.length === 0) {
        buttons.forEach(b => {
            let v = b.getAttribute('data-val');
            if(v === 'all') b.classList.add('btn-dark', 'active');
            else {
                b.classList.remove('active');
                if(v==='燈光') b.classList.replace('btn-warning', 'btn-outline-warning');
                if(v==='音響') b.classList.replace('btn-info', 'btn-outline-info');
                if(v==='常用') b.classList.replace('btn-success', 'btn-outline-success');
                if(v==='其他') b.classList.replace('btn-secondary', 'btn-outline-secondary');
            }
        });
    } else {
        document.querySelector('.f-cat-toggle[data-val="all"]').classList.remove('btn-dark', 'active');
        buttons.forEach(b => {
            let v = b.getAttribute('data-val');
            if(v === 'all') return;
            if(activeCategories.includes(v)) {
                b.classList.add('active');
                if(v==='燈光') b.classList.replace('btn-outline-warning', 'btn-warning');
                if(v==='音響') b.classList.replace('btn-outline-info', 'btn-info');
                if(v==='常用') b.classList.replace('btn-outline-success', 'btn-success');
                if(v==='其他') b.classList.replace('btn-outline-secondary', 'btn-secondary');
            } else {
                b.classList.remove('active');
                if(v==='燈光') b.classList.replace('btn-warning', 'btn-outline-warning');
                if(v==='音響') b.classList.replace('btn-info', 'btn-outline-info');
                if(v==='常用') b.classList.replace('btn-success', 'btn-outline-success');
                if(v==='其他') b.classList.replace('btn-secondary', 'btn-outline-secondary');
            }
        });
    }
    applyFilters();
}

function toggleStatusFilter(val) {
    const buttons = document.querySelectorAll('.f-status-toggle');
    if (val === 'all') {
        activeStatuses = [];
    } else {
        let idx = activeStatuses.indexOf(val);
        if (idx > -1) activeStatuses.splice(idx, 1);
        else activeStatuses.push(val);
        
        if (activeStatuses.length === 3) activeStatuses = [];
    }
    
    if (activeStatuses.length === 0) {
        buttons.forEach(b => {
            let v = b.getAttribute('data-val');
            if(v === 'all') b.classList.add('btn-dark', 'active');
            else {
                b.classList.remove('active');
                if(v==='正常') b.classList.replace('btn-primary', 'btn-outline-primary');
                if(v==='維修') b.classList.replace('btn-danger', 'btn-outline-danger');
                if(v==='退休') b.classList.replace('btn-secondary', 'btn-outline-secondary');
            }
        });
    } else {
        document.querySelector('.f-status-toggle[data-val="all"]').classList.remove('btn-dark', 'active');
        buttons.forEach(b => {
            let v = b.getAttribute('data-val');
            if(v === 'all') return;
            if(activeStatuses.includes(v)) {
                b.classList.add('active');
                if(v==='正常') b.classList.replace('btn-outline-primary', 'btn-primary');
                if(v==='維修') b.classList.replace('btn-outline-danger', 'btn-danger');
                if(v==='退休') b.classList.replace('btn-outline-secondary', 'btn-secondary');
            } else {
                b.classList.remove('active');
                if(v==='正常') b.classList.replace('btn-primary', 'btn-outline-primary');
                if(v==='維修') b.classList.replace('btn-danger', 'btn-outline-danger');
                if(v==='退休') b.classList.replace('btn-secondary', 'btn-outline-secondary');
            }
        });
    }
    applyFilters();
}

function applyFilters() {
    let count = 0;
    document.querySelectorAll('.eq-item').forEach(item => {
        let itemCatStr = item.getAttribute('data-cat') || '';
        let itemStatus = item.getAttribute('data-status') || '';
        let itemCategories = itemCatStr
            .replace(/[\[\]'\"]/g, '')
            .split(',')
            .map(c => c.trim())
            .filter(Boolean);
        
        let passCat = (activeCategories.length === 0)
            ? true
            : activeCategories.every(c => itemCategories.includes(c));
        let passStatus = (activeStatuses.length === 0)
            ? true
            : activeStatuses.includes(itemStatus);
        
        if (passCat && passStatus) { item.style.display = ''; count++; } 
        else { item.style.display = 'none'; }
    });
    
    document.getElementById('emptyAlert').style.display = (count === 0) ? '' : 'none';
    updateActiveIdList();
}

function updateActiveIdList() {
    currentActiveIds = [];
    document.querySelectorAll('#gridView .eq-item').forEach(item => {
        if(item.style.display !== 'none') currentActiveIds.push(item.getAttribute('data-id'));
    });
}

function navEquipment(direction) {
    let nextIdx = currentIdIndex + direction;
    if (nextIdx >= 0 && nextIdx < currentActiveIds.length) {
        openDetailModal(currentActiveIds[nextIdx]); 
    }
}

/* =========================================
   儀表板 - 最近活動紀錄表格排序功能 (日期修正版 + 動態箭頭)
========================================= */
function sortTable(n) {
    const table = document.getElementById("eventTable");
    if (!table) return;

    let rows, switching, i, x, y, shouldSwitch, dir, switchcount = 0;
    switching = true;
    dir = "asc"; // 預設點擊第一次的排序方向為「升冪 (asc)」

    while (switching) {
        switching = false;
        rows = table.rows;

        // 迴圈遍歷所有資料列 (跳過第0列，因為那是標題 thead)
        for (i = 1; i < (rows.length - 1); i++) {
            shouldSwitch = false;
            
            x = rows[i].getElementsByTagName("TD")[n];
            y = rows[i + 1].getElementsByTagName("TD")[n];
            
            if (!x || !y) continue;

            let valX = x.innerText.toLowerCase().trim().replace('#', '');
            let valY = y.innerText.toLowerCase().trim().replace('#', '');

            // 💡 使用正則表達式嚴格檢查是否為「純數字」
            let isNumX = /^\d+$/.test(valX);
            let isNumY = /^\d+$/.test(valY);

            // 只有純數字才轉為數字格式，否則維持 NaN 交給後方的字串比對
            let numX = isNumX ? parseInt(valX, 10) : NaN;
            let numY = isNumY ? parseInt(valY, 10) : NaN;

            // 根據升冪或降冪判斷是否需要交換位置
            if (dir === "asc") {
                if (!isNaN(numX) && !isNaN(numY)) {
                    if (numX > numY) { shouldSwitch = true; break; }
                } else {
                    if (valX > valY) { shouldSwitch = true; break; }
                }
            } else if (dir === "desc") {
                if (!isNaN(numX) && !isNaN(numY)) {
                    if (numX < numY) { shouldSwitch = true; break; }
                } else {
                    if (valX < valY) { shouldSwitch = true; break; }
                }
            }
        }
        
        if (shouldSwitch) {
            // 執行列的交換
            rows[i].parentNode.insertBefore(rows[i + 1], rows[i]);
            switching = true;
            switchcount++;
        } else {
            // 如果從頭到尾都沒有交換過，且目前是升冪，代表已經排好了
            // 將方向改為「降冪 (desc)」並再跑一次迴圈
            if (switchcount === 0 && dir === "asc") {
                dir = "desc";
                switching = true;
            }
        }
    }

    // ==========================================
    // 💡 新增：更新表頭的動態箭頭符號
    // ==========================================
    const headers = table.getElementsByTagName("TH");
    for (let j = 0; j < headers.length; j++) {
        let th = headers[j];
        
        // 只處理帶有 cursor-pointer (可點擊排序) 的表頭
        if (th.classList.contains('cursor-pointer')) {
            // 清除原有的任何箭頭符號與多餘空白
            let baseText = th.innerText.replace(' ↑', '').replace(' ↓', '').replace(' ↕', '').trim();
            
            if (j === n) {
                // 目前被點擊排序的欄位，根據最終的 dir 決定箭頭方向
                th.innerText = baseText + (dir === "asc" ? ' ↑' : ' ↓');
            } else {
                // 其他未被選取的欄位，恢復預設的無方向箭頭
                th.innerText = baseText + ' ↕';
            }
        }
    }
}

/* ==========================================================================
   🌓 Balance 系統主題切換核心邏輯 (支援跨頁面保留設定)
   ========================================================================== */
document.addEventListener("DOMContentLoaded", function () {
    const getStoredTheme = () => localStorage.getItem('balance_theme') || 'auto';
    const setStoredTheme = theme => localStorage.setItem('balance_theme', theme);

    // 計算並套用真正該顯示的主題
    const applyTheme = theme => {
        if (theme === 'auto') {
            const isSystemDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
            document.documentElement.setAttribute('data-bs-theme', isSystemDark ? 'dark' : 'light');
        } else {
            document.documentElement.setAttribute('data-bs-theme', theme);
        }
    };

    // 變更 Navbar 切換按鈕的外觀與文字狀態
    const updateDropdownUI = (theme) => {
        const dropdownBtn = document.querySelector('#themeDropdown');
        if (!dropdownBtn) return;

        const iconActive = dropdownBtn.querySelector('i');
        const textActive = dropdownBtn.querySelector('#theme-text-active') || dropdownBtn.querySelector('span:not(.d-lg-none)');

        // 各模式對應的圖示與語系標籤
        const themeMap = {
            'auto': { icon: 'bi-circle-half', text: '自動模式' },
            'light': { icon: 'bi-sun-fill', text: '淺色模式' },
            'dark': { icon: 'bi-moon-stars-fill', text: '深色模式' }
        };

        const currentConfig = themeMap[theme] || themeMap['auto'];
        
        // 更換按鈕樣式
        if (iconActive) iconActive.className = `bi ${currentConfig.icon}`;
        if (textActive) textActive.innerText = currentConfig.text;

        // 將當前被選取的選單項目標記為 active 狀態
        document.querySelectorAll('[data-bs-theme-value]').forEach(item => {
            const isActive = item.getAttribute('data-bs-theme-value') === theme;
            item.classList.toggle('active', isActive);
            if (item.classList.contains('js-drawer-theme-btn')) {
                item.classList.toggle('btn-light', isActive);
                item.classList.toggle('text-dark', isActive);
                item.classList.toggle('btn-outline-light', !isActive);
            }
        });

        if (typeof window.refreshPriorityNavbar === 'function') {
            window.refreshPriorityNavbar(true);
        }
    };

    // 監聽來自下拉選單的點擊事件
    document.querySelectorAll('[data-bs-theme-value]').forEach(toggle => {
        toggle.addEventListener('click', () => {
            const theme = toggle.getAttribute('data-bs-theme-value');
            setStoredTheme(theme);
            applyTheme(theme);
            updateDropdownUI(theme);
        });
    });

    // 監聽作業系統的主題變更（當使用者切換系統設定，且網頁設為「自動」時觸發）
    window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
        if (getStoredTheme() === 'auto') {
            applyTheme('auto');
        }
    });

    // 網頁載入完成後，執行第一次 UI 更新校正
    updateDropdownUI(getStoredTheme());
});

// 💡 完整的 Modal 開啟邏輯
function openDetailModal(eqId) {
    if (!window.rawEquipmentData) return;
    const data = window.rawEquipmentData[eqId];
    if (!data) return;
    
    currentIdIndex = currentActiveIds.indexOf(eqId);
    document.getElementById('md_title').innerText = data.name;
    document.getElementById('md_brand_model').innerText = data.brand_model || '未提供廠牌型號';

    // 取得狀態標籤元素並重置樣式
    const statusElem = document.getElementById('md_status');
    statusElem.style.backgroundColor = ''; 
    statusElem.className = 'badge small'; 

    if (data.status === '正常') {
        statusElem.innerText = '在社辦';
        statusElem.classList.add('bg-success', 'text-white');
    } 
    else if (data.status === '維修') {
        statusElem.innerText = '維修中';
        statusElem.classList.add('bg-danger', 'text-white');
    } 
    else if (data.status === '退休') {
        statusElem.innerText = '已退休';
        statusElem.classList.add('bg-secondary', 'text-white');
        statusElem.style.setProperty('background-color', '#495057', 'important');
    } 
    else {
        statusElem.innerText = data.status;
        statusElem.classList.add('bg-secondary', 'text-white');
    }
    
    document.getElementById('md_avail').innerText = data.available;
    document.getElementById('md_total').innerText = data.total;
    document.getElementById('md_unit_1').innerText = data.unit;
    document.getElementById('md_unit_2').innerText = data.unit;
    document.getElementById('md_remark').innerText = data.remark ? data.remark : '無相關備註說明資訊。';

    // ==========================================
    // 💡 財產標籤資料動態顯示邏輯 (支援多筆清冊資料)
    // ==========================================
    const propContainer = document.getElementById('md_property_data');
    const properties = data.prop; // 現在這是一個陣列

    const textOrNA = value => {
        if (value === null || value === undefined) return 'N/A';
        const text = String(value).trim();
        return text ? text : 'N/A';
    };

    if (properties && properties.length > 0) {
        const fragment = document.createDocumentFragment();
        let renderedCount = 0;
        
        properties.forEach((p, idx) => {
            const hasData = [
                p.category_no, p.start_seq, p.end_seq, p.summary, p.brand,
                p.unit, p.qty, p.account_date, p.purchase_date
            ].some(val => textOrNA(val) !== 'N/A');

            if (hasData) {
                if (renderedCount > 0) {
                    const divider = document.createElement('hr');
                    divider.className = 'my-3 border-secondary-subtle';
                    fragment.appendChild(divider);
                }

                const title = document.createElement('h6');
                title.className = 'fw-bold text-dark mb-2';
                title.appendChild(document.createTextNode(`清冊紀錄 #${idx + 1} `));
                const icon = document.createElement('i');
                icon.className = 'bi bi-folder2-open';
                title.prepend(icon);

                if (p.has_tag === 'true') {
                    const tagBadge = document.createElement('span');
                    tagBadge.className = 'badge bg-warning text-dark ms-2';
                    tagBadge.textContent = '含財產標籤';
                    title.appendChild(tagBadge);
                }

                const list = document.createElement('ul');
                list.className = 'mb-0 text-muted';
                list.style.listStyleType = 'none';
                list.style.paddingLeft = '0';

                const rows = [
                    ['分類編號', p.category_no],
                    ['起始序號', p.start_seq],
                    ['結尾序號', p.end_seq],
                    ['摘要', p.summary],
                    ['廠牌', p.brand],
                    ['單位', p.unit],
                    ['數量', p.qty],
                ];

                rows.forEach(([label, value]) => {
                    const item = document.createElement('li');
                    item.className = 'mb-1';
                    const strong = document.createElement('strong');
                    strong.textContent = `${label}：`;
                    item.appendChild(strong);
                    item.appendChild(document.createTextNode(` ${textOrNA(value)}`));
                    list.appendChild(item);
                });

                if (textOrNA(p.purchase_date) !== 'N/A') {
                    const item = document.createElement('li');
                    item.className = 'mb-1';
                    const strong = document.createElement('strong');
                    strong.textContent = '購置日期：';
                    item.appendChild(strong);
                    item.appendChild(document.createTextNode(` ${textOrNA(p.purchase_date)}`));
                    list.appendChild(item);
                } else if (textOrNA(p.account_date) !== 'N/A') {
                    const item = document.createElement('li');
                    item.className = 'mb-1';
                    const strong = document.createElement('strong');
                    strong.textContent = '入帳日期：';
                    item.appendChild(strong);
                    item.appendChild(document.createTextNode(` ${textOrNA(p.account_date)}`));
                    list.appendChild(item);
                }

                fragment.appendChild(title);
                fragment.appendChild(list);
                renderedCount += 1;
            }
        });
        
        propContainer.replaceChildren();
        if (renderedCount === 0) {
             propContainer.textContent = '清冊紀錄為空，無詳細資料。';
        } else {
             propContainer.appendChild(fragment);
        }

    } else {
        // 如果陣列是空的，代表沒有任何清冊資料
        propContainer.textContent = '此器材未登錄於社團財務管理清冊。';
    }

    // 分類標籤處理
    const catContainer = document.getElementById('md_categories');
    catContainer.innerHTML = '';
    data.categories.forEach(c => {
        let span = document.createElement('span');
        if (c === '燈光') span.className = 'badge bg-warning text-dark me-1';
        else if (c === '音響') span.className = 'badge bg-info text-dark me-1';
        else if (c === '常用') span.className = 'badge bg-success text-white me-1';
        else span.className = 'badge bg-secondary text-white me-1';
        span.innerText = c;
        catContainer.appendChild(span);
    });
    
    // 圖片輪播處理（使用安全 DOM API 與網址白名單，避免 XSS 注入）
    const carouselInner = document.getElementById('carouselImageContainer');
    const indContainer = document.getElementById('carouselIndicators');
    const fallbackImgUrl = /^(?:\/(?!\/)|https?:\/\/)/i.test(String(window.defaultImgPath || '').trim())
        ? String(window.defaultImgPath).trim()
        : '';

    const createSafeCarouselImage = (rawUrl, altText) => {
        const trimmedUrl = String(rawUrl || '').trim();
        const safeUrl = /^(?:\/(?!\/)|https?:\/\/)/i.test(trimmedUrl) ? trimmedUrl : fallbackImgUrl;
        const img = document.createElement('img');
        img.className = 'w-100 h-100 object-fit-contain';
        img.alt = altText;
        if (safeUrl) {
            img.src = safeUrl;
        }
        img.addEventListener('error', () => {
            if (fallbackImgUrl && img.getAttribute('src') !== fallbackImgUrl) {
                img.src = fallbackImgUrl;
            }
        }, { once: true });
        return img;
    };

    carouselInner.replaceChildren();
    if (indContainer) indContainer.replaceChildren();

    if (!Array.isArray(data.images) || data.images.length === 0) {
        const div = document.createElement('div');
        div.className = 'carousel-item active h-100';
        div.appendChild(createSafeCarouselImage(fallbackImgUrl, '預設照片'));
        carouselInner.appendChild(div);
    } else {
        data.images.forEach((imgUrl, i) => {
            const div = document.createElement('div');
            div.className = 'carousel-item h-100' + (i === 0 ? ' active' : '');
            div.appendChild(createSafeCarouselImage(imgUrl, '器材照片'));
            carouselInner.appendChild(div);

            if (indContainer) {
                const indBtn = document.createElement('button');
                indBtn.type = 'button';
                indBtn.setAttribute('data-bs-target', '#eqPhotoCarousel');
                indBtn.setAttribute('data-bs-slide-to', String(i));
                if (i === 0) indBtn.className = 'active';
                indBtn.setAttribute('aria-label', `Slide ${i + 1}`);
                indContainer.appendChild(indBtn);
            }
        });
    }
    
    const cPrev = document.querySelector('.carousel-control-prev');
    const cNext = document.querySelector('.carousel-control-next');
    if (data.images.length <= 1) {
        if(cPrev) cPrev.style.display = 'none';
        if(cNext) cNext.style.display = 'none';
        if(indContainer) indContainer.style.display = 'none';
    } else {
        if(cPrev) cPrev.style.display = 'flex';
        if(cNext) cNext.style.display = 'flex';
        if(indContainer) indContainer.style.display = 'flex';
    }

    document.getElementById('btnPrevEquipment').style.display = (currentIdIndex > 0) ? '' : 'none';
    document.getElementById('btnNextEquipment').style.display = (currentIdIndex < currentActiveIds.length - 1 && currentIdIndex !== -1) ? '' : 'none';
    
    let myCarousel = document.querySelector('#eqPhotoCarousel');
    let carouselInstance = bootstrap.Carousel.getInstance(myCarousel);
    if(!carouselInstance) {
        new bootstrap.Carousel(myCarousel, { interval: false, ride: false });
    } else {
        carouselInstance.to(0);
    }
    
    let modalEl = document.getElementById('detailModal');
    let modalInstance = bootstrap.Modal.getInstance(modalEl);
    if(!modalInstance) modalInstance = new bootstrap.Modal(modalEl);
    modalInstance.show();
}

/* =========================================
   器材總表 - 即時動態排序邏輯
========================================= */
function applySort(sortValue) {
    if (!window.rawEquipmentData) return;
    const [rule, dir] = sortValue.split('_');
    const mult = dir === 'asc' ? 1 : -1;

    // 更新清單檢視的表頭 UI (加上箭頭)
    document.querySelectorAll('.sort-th').forEach(th => {
        let thSort = th.getAttribute('data-sort');
        let baseText = th.innerText.replace(' ↑', '').replace(' ↓', '').replace(' ↕', '');
        if (thSort === rule) {
            th.innerText = baseText + (dir === 'asc' ? ' ↑' : ' ↓');
        } else {
            th.innerText = baseText + ' ↕';
        }
    });

    const gridContainer = document.getElementById('gridView');
    const listContainer = document.querySelector('#listTable tbody');
    if (!gridContainer || !listContainer) return;

    // 將兩種檢視模式的 DOM 節點轉為陣列
    let gridItems = Array.from(gridContainer.querySelectorAll('.eq-item'));
    let listItems = Array.from(listContainer.querySelectorAll('.eq-item'));

    // 核心演算法
    const sortFunc = (a, b) => {
        let dataA = window.rawEquipmentData[a.getAttribute('data-id')];
        let dataB = window.rawEquipmentData[b.getAttribute('data-id')];
        if (!dataA || !dataB) return 0;

        let res = 0;
        if (rule === 'name') {
            let valA = dataA.name.trim(); let valB = dataB.name.trim();
            let isNumA = /^\d+$/.test(valA); let isNumB = /^\d+$/.test(valB);
            
            if (isNumA && isNumB) {
                res = parseInt(valA, 10) - parseInt(valB, 10);
            } else {
                // 文字夾雜數字時的自然排序 (如: 喇叭 1 < 喇叭 2 < 喇叭 10)
                res = valA.localeCompare(valB, 'zh-TW', {numeric: true});
            }
        } else if (rule === 'cat') {
            let catA = dataA.categories || [];
            let catB = dataB.categories || [];
            if (catA.length !== catB.length) {
                res = catA.length - catB.length;
            } else {
                // 數量相同時，比較文字筆畫 (zh-TW 的預設行為)
                res = catA.join('').localeCompare(catB.join(''), 'zh-TW');
            }
        } else if (rule === 'status') {
            // 指定排序順序: 正常(在社辦) -> 退休 -> 維修
            const statusOrder = {'正常': 1, '退休': 2, '維修': 3};
            res = (statusOrder[dataA.status] || 99) - (statusOrder[dataB.status] || 99);
        } else if (rule === 'avail') {
            res = parseInt(dataA.available, 10) - parseInt(dataB.available, 10);
        } else if (rule === 'total') {
            res = parseInt(dataA.total, 10) - parseInt(dataB.total, 10);
        } else if (rule === 'id') {
            res = parseInt(dataA.id, 10) - parseInt(dataB.id, 10);
        } else if (rule === 'date') {
            // 💡 邏輯：找出最適用的日期，並統一轉為 YYYYMMDD 格式比對
            const getComparableDate = (data) => {
                let bestDate = '';
                if (data.prop && data.prop.length > 0) {
                    for (let p of data.prop) {
                        let pd = (p.purchase_date && p.purchase_date !== 'N/A') ? p.purchase_date.trim() : '';
                        let ad = (p.account_date && p.account_date !== 'N/A') ? p.account_date.trim() : '';
                        let targetDate = pd || ad;
                        if (targetDate && (!bestDate || targetDate > bestDate)) {
                            bestDate = targetDate;
                        }
                    }
                }
                if (!bestDate) return '';
                
                // 拆解日期字串，判斷民國年並加 1911，轉為 8 碼純數字 (例如: 110.05.20 -> 20210520)
                let parts = bestDate.split(/[-./]/);
                if (parts.length >= 3) {
                    let y = parseInt(parts[0], 10);
                    let m = parts[1].padStart(2, '0');
                    let d = parts[2].padStart(2, '0');
                    if (y < 1000) y += 1911; 
                    return `${y}${m}${d}`;
                }
                return bestDate.replace(/[-./]/g, ''); 
            };

            let strA = getComparableDate(dataA);
            let strB = getComparableDate(dataB);

            if (strA !== '' && strB !== '') {
                res = strA.localeCompare(strB);
            } else if (strA === '' && strB === '') {
                // 都沒有日期，依照建立順序排
                res = parseInt(dataA.id, 10) - parseInt(dataB.id, 10);
            } else {
                // 💡 確保沒有日期的器材永遠沉在最下面，直接回傳結果，不受升降冪 (mult) 影響
                return (strA !== '') ? -1 : 1;
            }
        }
        
        // 若完全相同，一律使用「名稱正序」作為第二順位
        if (res === 0) {
            return dataA.name.localeCompare(dataB.name, 'zh-TW', {numeric: true});
        }
        return res * mult;
    };

    // 排序陣列，並透過 appendChild 重新寫回網頁 (瀏覽器會自動搬移現有節點)
    gridItems.sort(sortFunc).forEach(item => gridContainer.appendChild(item));
    listItems.sort(sortFunc).forEach(item => listContainer.appendChild(item));

    // 更新圖片輪播與切換的順序陣列
    updateActiveIdList();
}

function handleTableSort(criteria) {
    const selectElem = document.getElementById('sortSelect');
    if (!selectElem) return;
    
    let [currentRule, currentDir] = selectElem.value.split('_');
    let newDir = 'asc';
    
    // 如果點擊的是原本就在排的規則，就將方向反轉
    if (currentRule === criteria && currentDir === 'asc') {
        newDir = 'desc';
    }
    
    // 同步更新右上角下拉選單的值，並觸發排序
    selectElem.value = `${criteria}_${newDir}`;
    applySort(selectElem.value);
}