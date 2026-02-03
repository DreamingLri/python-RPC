import ipaddress
import selectors
import socket
import json
import argparse
from socket import *


def add(a, b):
    return a + b

def sub(a, b):
    return a - b

def mul(a, b):
    return a * b

def div(a, b):
    if b != 0:
        return a / b
    else:
        return 'Error: Division by zero'

def mod(a, b):
    if b != 0:
        return a % b
    else:
        return 'Error: Division by zero'
    
def pow(a, b):
    return a ** b

def max(a, b):
    return a if a > b else b

def min(a, b):
    return a if a < b else b

def sqrt(a):
    if a < 0:
        return "Error: Negative input for sqrt"
    return a ** 0.5

def is_odd(a):
    return a % 2 != 0

def is_even(a):
    return a % 2 == 0

def parse_args():
    parser = argparse.ArgumentParser(description='RPC Client Starter')
    parser.add_argument(
        '-l', '--listen-ip',
        type=str,
        help='Server Listen IP',
        required=False,
        default='0.0.0.0'
        )
    
    parser.add_argument(
        '-p', '--listen-port',
        type=int,
        help='Server Listen Port',
        required=True
        )
    
    parser.add_argument(
        '-n', '--name',
        type=str,
        help='Server Name',
        default='RPC Server',
        required=False
        )
    return parser.parse_args()

def recv_all(sock):
    # Read length
    length_bytes = b''
    while len(length_bytes) < 4:
        try:
            chunk = sock.recv(4 - len(length_bytes))
            if not chunk:
                return None
            length_bytes += chunk
        except timeout:
            return None
        except Exception:
            return None

    length = int.from_bytes(length_bytes, byteorder='big')

    # Read body
    data = b''
    while len(data) < length:
        try:
            chunk = sock.recv(length - len(data))
            if not chunk:
                return None
            data += chunk
        except timeout:
            return None
        except Exception:
            return None

    return length_bytes + data

# 解决粘包问题
def format_message(data):
    data = json.dumps(data).encode()
    return len(data).to_bytes(4, byteorder='big') + data

def parse_message(data):
    if not data:
        return None
    message_length = int.from_bytes(data[:4], byteorder='big')
    if len(data) < 4 + message_length:
        return None
    return json.loads(data[4:4 + message_length].decode())

class RPCServer:
    def __init__(self, ip, port, name):
        self.function_list = {}
        self.name = name
        self.ip = ip
        self.port = port
        self.selector = selectors.DefaultSelector()

    def register_function(self, name, func):
        #注册函数
        self.function_list[name] = func
        #连接注册中心
        registerSocket = socket(AF_INET, SOCK_STREAM)
        registerSocket.settimeout(5)
        try:
            registerSocket.connect(('127.0.0.1', 8080))
        except ConnectionError as e:
            print('Cannot connect to registrar')
            registerSocket.close()
            return
        data = {
            'function': 'register',
            'name': name
        }
        #发送注册消息
        registerSocket.sendall(format_message(data))
        #接收注册结果
        result = recv_all(registerSocket)
        result = parse_message(result)
        if result is None:
            print('Cannot parse message or timeout')
            registerSocket.close()
            return
        #输出注册结果
        print(result['name'] + ' ' + result['message'])
        registerSocket.close()
    
    def run_server(self):
        print('Starting server...')
        
        self.set_online()

        if ipaddress.ip_address(self.ip).version == 4:
            ServerSocket = socket(AF_INET, SOCK_STREAM)
        else:
            self.ip = ipaddress.IPv6Address(self.ip).compressed
            ServerSocket = socket(AF_INET6, SOCK_STREAM, 0)
        ServerSocket.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
        ServerSocket.bind((self.ip, self.port))
        ServerSocket.listen(1024)
        ServerSocket.setblocking(False)
        
        self.selector.register(ServerSocket, selectors.EVENT_READ, self.accept)
        
        print(f'Server started on {self.ip}:{self.port}')
        while True:
            try:
                events = self.selector.select(timeout=None)
                for key, mask in events:
                    callback = key.data
                    callback(key.fileobj, mask)
            except KeyboardInterrupt:
                print("Stopping server...")
                break
            except Exception as e:
                print(f"Error in event loop: {e}")

    def accept(self, sock, mask):
        conn, addr = sock.accept()
        print(f'Connection from {addr}')
        conn.setblocking(False)
        self.selector.register(conn, selectors.EVENT_READ, self.read)

    def read(self, conn, mask):
        try:
            self.handle_rpc(conn)
        finally:
            self.selector.unregister(conn)
            # handle_rpc closes connection, but let's make sure
            # If handle_rpc closes it, unregistering is enough?
            # unregister must happen before close if using epoll, usually.
            # handle_rpc closes it inside.
            pass

    def handle_rpc(self, connection):
        connection.settimeout(5)
        try:
            data = recv_all(connection)
        except timeout:
            print('Request timeout')
            connection.close()
            return
        except ConnectionError as e:
            print('Cannot receive message {}'.format(str(e)))
            connection.close()
            return
        except Exception:
            connection.close()
            return
        
        data = parse_message(data)

        if data is None:
            print('Cannot parse message')
            connection.close()
            return
        
        if data['function'] == 'heartbeat':
            result = {
                'function': 'heartbeat',
                'result': 'OK'
            }
            connection.sendall(format_message(result))
            connection.close()
            return
        
        try:
            func_name = data['function']
            args = data['args']
        except KeyError:
            print('Invalid request')
            connection.close()
            return
        
        if self.function_list.get(func_name) is None:
            data = {
                'result': 'Function not found'
            }
            try:
                connection.sendall(format_message(data))
                connection.close()
            except timeout:
                print('Send message timeout')
                connection.close()
            except Exception as e:
                print('Send message error {}'.format(str(e)))
                connection.close()
        else:
            try:
                result = self.function_list[func_name](*args)
            except Exception as e:
                result = f'Error: {str(e)}'
            
            data = {
                'result': result
            }
            try:
                connection.sendall(format_message(data))
                connection.close()
            except timeout:
                print('Send message timeout')
                connection.close()
            except Exception as e:
                print('Send message error {}'.format(str(e)))
                connection.close()

    # 发送上线消息
    def set_online(self):
        ip = '127.0.0.1'
        port = 8080
        onlineSocket = socket(AF_INET, SOCK_STREAM)
        onlineSocket.settimeout(5)
        try:
            onlineSocket.connect((ip, port))
        except Exception as e:
            print(f'Cannot connect to registrar: {e}')
            onlineSocket.close()
            return

        # 上线消息内容
        data = {
            'function': 'online',
            'name': self.name,
            'ip': self.ip,
            'port': self.port
        }
        try:
            # 发送消息
            onlineSocket.sendall(format_message(data))
            # 接收回复
            result = recv_all(onlineSocket)
            result = parse_message(result)
            # 输出回复
            print(result)
        except timeout:
            print('Connect registrar timeout')
        except ConnectionError as e:
            print('Cannot registrar error {}'.format(str(e)))
        except Exception as e:
             print(f'Error set_online: {e}')

        onlineSocket.close()


if __name__ == '__main__':
    args = parse_args()
    ip = args.listen_ip
    port = args.listen_port
    name = args.name


    server = RPCServer(ip, port, name)
    server.register_function('add', add)
    server.register_function('sub', sub)
    server.register_function('mul', mul)
    server.register_function('div', div)
    server.register_function('mod', mod)
    server.register_function('pow', pow)
    server.register_function('max', max)
    server.register_function('min', min)
    server.register_function('sqrt', sqrt)
    server.register_function('is_odd', is_odd)
    server.register_function('is_even', is_even)
    server.run_server()
