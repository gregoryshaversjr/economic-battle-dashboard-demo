"""Container entry point configuration."""
import os

bind = f"0.0.0.0:{int(os.environ.get('PORT', '8080'))}"
pythonpath = 'app'
workers = 1
threads = 4
timeout = 30
# Cloud Run terminates HTTPS before forwarding to this container.
# Direct local serving retains Gunicorn's default trusted-proxy restriction.
forwarded_allow_ips = '*' if os.environ.get('K_SERVICE') else '127.0.0.1,::1'
accesslog = None
errorlog = '-'
control_socket_disable = True
