# i-Life Orders + payments baked into the official ERPNext v15 image
FROM frappe/erpnext:v15

# official v15 image tidak memuat payments (dependency ERPNext).
# clone + pip install manual (bukan bench get-app) supaya "bench build"
# frontend payments yang gagal di container tidak dijalankan - kita tidak
# butuh aset frontend payments.
# Ditaruh SEBELUM COPY app supaya rebuild kode ilife_orders tidak mengulang
# clone + install payments (layer cache).
RUN cd /home/frappe/frappe-bench \
    && git clone https://github.com/frappe/payments.git --branch version-15 --depth 1 --origin upstream apps/payments \
    && ./env/bin/pip install --quiet -e apps/payments

COPY --chown=frappe:frappe . /home/frappe/frappe-bench/apps/ilife_orders

RUN cd /home/frappe/frappe-bench \
    && ./env/bin/pip install --quiet -e apps/ilife_orders \
    && ./env/bin/python -c "import ilife_orders, payments; print('ilife_orders + payments installed')"

# ekspos public/ app lewat assets dir (symlink sama seperti app core)
RUN ln -sfn /home/frappe/frappe-bench/apps/ilife_orders/ilife_orders/public /home/frappe/frappe-bench/assets/ilife_orders
