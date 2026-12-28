import { Flower } from '../Flower';
import { SignUp } from '../SignUp';
import { Mark } from '../Symbols';

/** Sign-up and footer. About, Contact, Terms, Privacy, X and LinkedIn have no real links yet (data-todo). */
export function Footer() {
  return (
    <footer className="foot" id="join">
      <i className="ln" aria-hidden="true"></i>
      <div className="in">
        <div className="jc">
          <Flower />
          <h2>Get early access to your first eval</h2>
          <SignUp />
        </div>
        <div className="fg">
          <Mark />
          <div><h3>Menu</h3><ul><li><a href="#see">See it work</a></li><li><a href="#how">Why AI fails</a></li><li><a href="#products">Products</a></li><li><a href="#steps">How it works</a></li><li><a href="#questions">Questions</a></li></ul></div>
          <div><h3>Company</h3><ul><li><a data-todo="">About</a></li><li><a data-todo="">Contact</a></li><li><a data-todo="">Terms</a></li><li><a data-todo="">Privacy</a></li></ul></div>
          <div><h3>Social</h3><ul><li><a data-todo="">X</a></li><li><a data-todo="">LinkedIn</a></li></ul></div>
        </div>
        <p className="cr">© 2026. All rights reserved.</p>
      </div>
    </footer>
  );
}
