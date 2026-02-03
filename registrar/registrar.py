import socket
from socket import *
import json
import threading
import time
import argparse

def parse_args():
    parser = argparse.ArgumentParser(description='RPC registrar Server Starter')
    parser.add_argument(
        '-i', '--ip',
        type=str,
        help='Registrar Server IP',
        required= False,
        default='127.0.0.1'
        )
    
    parser.add_argument(
        '-p', '--port',
        type=int,
        help='Registrar Server Port',
        required= False,
        default= 8080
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

class RegisterCenter:
    def __init__(self):
        self.function_list = []
        self.server_list = []
        self.counter = 0
        self.lock = threading.RLock()

    def run_register(self, ip, port):
        print('Starting registrar...')
        RegisterSocket = socket(AF_INET, SOCK_STREAM)
        RegisterSocket.setsockopt(SOL_SOCKET, SO_REUSEADDR, 1)
        RegisterSocket.bind((ip, port))
        RegisterSocket.listen()
        print(f'Registrar started on {ip}:{port}')
        while True:
            connection, address = RegisterSocket.accept()
            t = threading.Thread(target=self.function_service, args=(connection,))
            t.start()

    def heartbeat(self, server):
        # 每隔5秒进行一次心跳检测
        while True:
            time.sleep(5)
            # 如果服务器不在服务器列表中，则退出
            with self.lock:
                if server not in self.server_list:
                    break
            try:
                # 向服务器发送心跳包
                heartbeatSocket = socket(AF_INET, SOCK_STREAM)
                heartbeatSocket.settimeout(2)
                heartbeatSocket.connect((server[1], server[2]))
                data = {
                    'function': 'heartbeat'
                }
                heartbeatSocket.sendall(format_message(data))
                # 接收服务器返回的心跳包
                result = recv_all(heartbeatSocket)
                result = parse_message(result)
                heartbeatSocket.close()
                if result is None:
                    raise ConnectionError("Heartbeat failed/timeout")
            # 如果服务器连接失败，则输出服务器下线信息，并将服务器从服务器列表中删除
            except (ConnectionError, timeout, OSError) as e:
                print(f'Server {server[0]} is offline: {e}')
                with self.lock:
                    if server in self.server_list:
                        self.server_list.remove(server)
                break
                

    def list_functions(self):
        with self.lock:
            return list(self.function_list)
    
    def register_function(self, name):
        with self.lock:
            self.function_list.append(name)

    def delete_function(self, name):
        with self.lock:
            if name in self.function_list:
                self.function_list.remove(name)
    
    def function_service(self, connection):
        connection.settimeout(5)
        try:
            data = recv_all(connection)
        except timeout:
            print('Connection timeout')
            connection.close()
            return
        except Exception:
             connection.close()
             return
        
        data = parse_message(data)
        if data is None:
            connection.close()
            return

        # 对函数进行判断，如果函数不存在则注册，否则返回函数已存在
        if data['function'] == 'register':
            # 未出现过的函数则注册
            with self.lock:
                if data['name'] not in self.function_list:
                    self.register_function(data['name'])
                    data = {
                        'message': 'Registered',
                        'name': data['name']
                    }
                    connection.sendall(format_message(data))
                    print(f'Function {data["name"]} registered')
                # 已存在的函数则返回函数已存在
                else:
                    data = {
                        'message': 'Function already exists',
                        'name': data['name']
                    }
                    connection.sendall(format_message(data))

        elif data['function'] == 'list':
            # 进行消息序列化
            data = format_message(self.list_functions())
            connection.sendall(data)

        elif data['function'] == 'delete':
            self.delete_function(data['name'])
            data = {
                'message': 'Deleted',
                'name': data['name']
            }
            connection.sendall(format_message(data))

        elif data['function'] == 'online':
            server_info = (data['name'], data['ip'], data['port'])
            start_thread = False
            with self.lock:
                # 未出现过的服务器则注册
                if server_info not in self.server_list:
                    # 将服务器信息加入服务器列表
                    self.server_list.append(server_info)
                    start_thread = True

            if start_thread:
                # 输出服务器上线信息
                print(f'Server {data["name"]} is online')
                # 返回服务器已在线
                connection.sendall(format_message('Server {} is online'.format(data['name'])))
                # 创建线程进行心跳检测
                thread = threading.Thread(target=self.heartbeat, args=(server_info,))
                thread.start()
            else:
                # 已存在的服务器则返回服务器已在线
                connection.sendall(format_message('Server already online'))

        elif data['function'] == 'list_online_servers':
            with self.lock:
                data = format_message(self.server_list)
            connection.sendall(data)

        elif data['function'] == 'join_server':
            server = None
            with self.lock:
                if len(self.server_list) == 0:
                    connection.sendall(format_message('No server to connect'))
                else:
                    # 轮询算法
                    if self.counter >= len(self.server_list):
                        self.counter = 0
                    server = self.server_list[self.counter]
                    self.counter = (self.counter + 1) % len(self.server_list)

            if server:
                connection.sendall(format_message(server))             

        else:
            connection.sendall(format_message('Function not found'))

        connection.close()

            

if __name__ == '__main__':
    args = parse_args()
    ip = args.ip
    port = args.port
    register = RegisterCenter()
    register.run_register(ip, port)
