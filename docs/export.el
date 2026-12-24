;; Setup Package Manager (to fetch ox-rst automatically)
(require 'package)
(add-to-list 'package-archives '("melpa" . "https://melpa.org/packages/") t)
(package-initialize)

;; Ensure ox-rst is present
(unless (package-installed-p 'ox-rst)
  (package-refresh-contents)
  (package-install 'ox-rst))

(require 'ox-rst)

(defun pytest-pep723-manual-link (text backend _info)
  "Keep links between Org chapters on the published HTML pages."
  (if (eq backend 'rst)
      (replace-regexp-in-string
       "<\\([[:alnum:]_./-]+\\)\\.rst\\(#[^>]+\\)?>" "<\\1.html\\2>" text)
    text))

(add-to-list 'org-export-filter-link-functions #'pytest-pep723-manual-link)
(require 'ox-publish)

;; Define the Publishing Project
(setq org-publish-project-alist
      '(("sphinx-rst"
         :base-directory "./orgmode/"
         :base-extension "org"
         :publishing-directory "./source/"
         :publishing-function org-rst-publish-to-rst
         :recursive t
         :headline-levels 4)))

;; Run the publish
(org-publish "sphinx-rst" t)

;; A standalone error page keeps its links and styles at any request depth.
(require 'ox-html)
(let* ((root (file-name-directory load-file-name))
       (target (expand-file-name "source/404.html" root)))
  (with-current-buffer (find-file-noselect (expand-file-name "404.org" root))
    (org-export-to-file 'html target nil nil nil nil)
    (kill-buffer)))
