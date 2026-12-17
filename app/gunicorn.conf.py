"""Container entry point configuration."""
import os

bind = f"0.0.0.0:{int(os.environ.get('PORT', '8080'))}"
pythonpath = 'app'
workers = 1
threads = 4
timeout = 30
accesslog = None
errorlog = '-'
control_socket_disable = True
